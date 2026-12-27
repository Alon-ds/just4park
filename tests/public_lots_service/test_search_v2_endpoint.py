"""Hard constraints of Search V2 through the real endpoint. The route provider is mocked."""

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.prediction_service import serving as prediction_serving
from services.public_lots_service.routes import lots as lots_routes
from services.public_lots_service.services.routing_policy import routing_policy
from services.public_lots_service.services.tariff_repository import upsert_operator, upsert_tariff
from services.shared.config import settings
from services.shared.models import LotStatus, OccupancySnapshot
from tests.public_lots_service.conftest import CENTER, add_lot

ARRIVAL = datetime(2030, 1, 1, 8, 0, tzinfo=UTC)
Search = Callable[..., Awaitable[httpx.Response]]


@pytest.fixture
def search(authed_client: httpx.AsyncClient) -> Search:
    async def post(**body: object) -> httpx.Response:
        payload = {"destination": {"lat": CENTER[0], "lon": CENTER[1]}, **body}
        return await authed_client.post("/v1/lots/search/v2", json=payload)

    return post


@pytest.fixture
def verified_tariffs() -> Callable[[AsyncSession, int], Awaitable[None]]:
    async def register(session: AsyncSession, hourly_agorot: int) -> None:
        await upsert_tariff(
            session,
            lot_id="a",
            source_name="Synthetic rate sheet",
            source_url="https://example.com/synthetic-rates",
            effective_from=date(2030, 1, 1),
            effective_until=date(2030, 12, 31),
            verification_status="verified",
            collected_at=datetime(2026, 12, 6, 12, tzinfo=UTC),
            verified_at=datetime(2026, 12, 7, tzinfo=UTC),
            raw_source_text=f"Synthetic verified hourly rate: {hourly_agorot} agorot",
            rules=[
                {
                    "type": "hourly",
                    "amount_agorot": hourly_agorot,
                    "increment_minutes": 60,
                }
            ],
        )

    return register


async def lot(session: AsyncSession, tariff_day: float | None) -> None:
    await add_lot(session, "a", CENTER[0], CENTER[1], tariff_day=tariff_day)
    await session.commit()


@pytest.mark.parametrize("city", ["tel_aviv", "Tel Aviv", "תל אביב", "תל אביב-יפו"])
async def test_city_aliases_match_canonical_public_lot_city(
    search: Search, db_session: AsyncSession, city: str
) -> None:
    await lot(db_session, 20.0)
    body = (await search(**stay(), city=city)).json()
    assert body["total_candidates"] == 1


def stay(minutes: int = 120) -> dict[str, object]:
    return {"arrival_at": ARRIVAL.isoformat(), "duration_minutes": minutes}


@pytest.mark.parametrize(("tariff_day", "budget"), [(0.0, 0), (None, 10_000), (20.0, 1_000_000)])
async def test_unverified_or_unknown_tariffs_never_satisfy_a_budget(
    search: Search, db_session: AsyncSession, tariff_day: float | None, budget: int
) -> None:
    await lot(db_session, tariff_day)
    body = (await search(**stay(), max_total_agorot=budget)).json()
    assert body["recommendations"] == []
    assert body["constraint_messages"]


async def test_without_a_budget_an_unknown_price_stays_unknown(
    search: Search, db_session: AsyncSession
) -> None:
    await lot(db_session, None)
    (found,) = (await search(**stay())).json()["recommendations"]
    assert (found["price"]["status"], found["price"]["total_agorot"]) == ("unavailable", None)
    assert found["price"]["tariff_confidence"] == "unknown"
    assert found["price"]["tariff_observed_at"] is None
    assert found["availability"]["tier"] == "UNKNOWN"


async def test_verified_free_parking_satisfies_a_zero_budget(
    search: Search,
    db_session: AsyncSession,
    verified_tariffs: Callable[[AsyncSession, int], Awaitable[None]],
) -> None:
    await lot(db_session, 0.0)
    await verified_tariffs(db_session, 0)
    (found,) = (await search(**stay(), max_total_agorot=0)).json()["recommendations"]
    assert (found["price"]["status"], found["price"]["total_agorot"]) == ("exact", 0)
    assert found["price"]["tariff_confidence"] == "verified"
    assert found["price"]["tariff_observed_at"] == "2026-12-06T12:00:00Z"


async def test_unsupported_verified_tariff_is_partial_and_never_passes_budget(
    search: Search, db_session: AsyncSession
) -> None:
    await lot(db_session, None)
    await upsert_tariff(
        db_session,
        lot_id="a",
        source_name="Verified but unsupported rate sheet",
        source_url="https://example.com/unsupported-rates",
        effective_from=date(2030, 1, 1),
        effective_until=date(2030, 12, 31),
        verification_status="verified",
        verified_at=datetime(2026, 12, 7, tzinfo=UTC),
        collected_at=datetime(2026, 12, 6, 12, tzinfo=UTC),
        raw_source_text="Verified terms that the calculator cannot represent",
        rules=[{"type": "weekend_only", "amount_agorot": 1000}],
    )
    body = (
        await search(
            **stay(),
            max_total_agorot=100_000,
            include_unknown_price_alternatives=True,
        )
    ).json()
    assert body["recommendations"] == []
    (candidate,) = body["unknown_price_alternatives"]
    assert candidate["price"]["status"] == "unavailable"
    assert candidate["price"]["tariff_confidence"] == "partial"
    assert candidate["price"]["total_agorot"] is None


async def test_local_v1_preview_uses_candidate_eta_without_opening_production_gate(
    search: Search, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    from services.prediction_service.v1 import HistoricalParkingModel, Observation

    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return issue if tz else issue.replace(tzinfo=None)

    monkeypatch.setattr(lots_routes, "datetime", FrozenDateTime)
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "experimental_preview")
    monkeypatch.setattr(settings, "PREDICTION_V1_PREVIEW_ENABLED", True)
    monkeypatch.setattr(settings, "PREDICTION_RELEASE_GATE_PASSED", False)
    history_dates = [datetime(2026, 11, day, 8, 27, tzinfo=UTC) for day in (4, 11, 18, 25)] + [
        datetime(2026, 12, 2, 8, 27, tzinfo=UTC)
    ]
    observations = tuple(
        Observation(
            "a",
            at,
            at,
            "AVAILABLE",
            True,
        )
        for at in history_dates
    )
    artifact = HistoricalParkingModel.create_artifact(list(observations), "a" * 64)
    artifact_path = tmp_path / "v1.json"
    artifact_path.write_text(json.dumps(artifact))
    monkeypatch.setattr(settings, "PREDICTION_V1_ARTIFACT_PATH", str(artifact_path))
    monkeypatch.setattr(settings, "PREDICTION_V1_ARTIFACT_ROOT", str(tmp_path))
    monkeypatch.setattr(
        settings,
        "PREDICTION_V1_ARTIFACT_SHA256",
        hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
    )
    await lot(db_session, None)

    body = (
        await search(arrival_at=(issue + timedelta(minutes=27)).isoformat(), duration_minutes=60)
    ).json()
    (found,) = body["recommendations"]

    assert datetime.fromisoformat(found["parking_arrival_at"]) == issue + timedelta(minutes=27)
    assert found["arrival_prediction"]["model_horizon_minutes"] == 30
    assert found["arrival_prediction"]["availability_probability"] is None
    assert found["arrival_prediction"]["validated_for_production"] is False
    assert found["arrival_prediction"]["unavailable_reason"] is not None
    assert found["arrival_prediction"]["serving_mode"] == "experimental"
    assert found["arrival_prediction"]["validated_for_production"] is False


@pytest.mark.parametrize(("budget", "count"), [(3999, 0), (4000, 1)])
async def test_exact_price_is_compared_with_the_budget_to_the_agora(
    search: Search,
    db_session: AsyncSession,
    verified_tariffs: Callable[[AsyncSession, int], Awaitable[None]],
    budget: int,
    count: int,
) -> None:
    await lot(db_session, 20.0)
    await verified_tariffs(db_session, 2000)
    body = (await search(**stay(), max_total_agorot=budget)).json()
    assert len(body["recommendations"]) == count


async def test_negative_tariff_and_negative_budget_are_not_accepted(
    search: Search, db_session: AsyncSession
) -> None:
    await lot(db_session, -5.0)
    assert (await search(**stay(), max_total_agorot=10_000)).json()["recommendations"] == []
    assert (await search(**stay(), max_total_agorot=-1)).status_code == 422


async def test_missing_route_and_arrival_means_no_price_and_no_invented_arrival(
    search: Search,
    db_session: AsyncSession,
    verified_tariffs: Callable[[AsyncSession, int], Awaitable[None]],
) -> None:
    await lot(db_session, 20.0)
    await verified_tariffs(db_session, 2000)
    request = {"departure_at": ARRIVAL.isoformat(), "duration_minutes": 60}
    (found,) = (await search(**request)).json()["recommendations"]
    assert found["parking_arrival_at"] is None
    assert found["price"]["status"] == "unavailable"
    assert (await search(**request, max_total_agorot=10_000)).json()["recommendations"] == []


@pytest.mark.parametrize(
    "interval",
    [
        {"arrival_at": ARRIVAL.isoformat(), "exit_at": ARRIVAL.isoformat()},
        {"exit_at": "2020-01-01T00:00:00Z"},
        {
            "departure_at": ARRIVAL.isoformat(),
            "exit_at": (ARRIVAL + timedelta(hours=2)).isoformat(),
            "duration_minutes": 60,
        },
    ],
    ids=["exit-not-after-arrival", "exit-already-past", "two-unreconciled-constraints"],
)
async def test_invalid_parking_interval_is_422(search: Search, interval: dict[str, object]) -> None:
    resp = await search(**interval)
    assert resp.status_code == 422, resp.text


class SlowTraffic:
    def calculate_routes(self, **_: object) -> dict:
        return {"Routes": [{"Summary": {"Duration": 600}}]}


async def test_lot_reached_after_the_fixed_exit_is_removed(
    search: Search, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "SEARCH_V2_ROUTING_ENABLED", True)
    monkeypatch.setattr(routing_policy, "_client_factory", SlowTraffic)
    await lot(db_session, 20.0)
    body = (
        await search(
            origin={"lat": 31.9, "lon": 34.8},
            departure_at=ARRIVAL.isoformat(),
            exit_at=(ARRIVAL + timedelta(minutes=5)).isoformat(),
        )
    ).json()
    assert body["recommendations"] == []
    assert any("exit" in message for message in body["constraint_messages"])


async def test_exhausted_route_budget_degrades_the_search(
    search: Search, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "SEARCH_V2_ROUTING_ENABLED", True)
    monkeypatch.setattr(settings, "SEARCH_V2_ROUTE_CALLS_PER_DAY", 0)
    monkeypatch.setattr(routing_policy, "_client_factory", SlowTraffic)
    await lot(db_session, 20.0)
    body = (await search(origin={"lat": 31.9, "lon": 34.8})).json()
    (found,) = body["recommendations"]
    assert found["driving"]["status"] == "unavailable"
    assert any("budget" in message for message in body["degradation_messages"])


@pytest.mark.parametrize("failure", [None, "prediction", "pricing", "shadow"])
async def test_candidate_eta_prediction_and_price_failures_are_isolated(
    monkeypatch: pytest.MonkeyPatch, failure: str | None
) -> None:
    from types import SimpleNamespace

    from services.public_lots_service.services.occupancy_provider import OccupancyReading
    from services.public_lots_service.services.pricing import Tariff
    from services.shared.schemas.search_v2 import CoordV2, SearchRequestV2

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            frozen = ARRIVAL
            return frozen.astimezone(tz) if tz else frozen.replace(tzinfo=None)

    monkeypatch.setattr(settings, "SEARCH_V2_ROUTING_ENABLED", True)
    monkeypatch.setattr(
        settings, "PREDICTION_MODE", "shadow" if failure == "shadow" else "synthetic_demo"
    )
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(lots_routes, "datetime", FrozenDateTime)
    lot = SimpleNamespace(id="a", name="Fixture lot", lat=CENTER[0], lon=CENTER[1], address=None)

    class Result:
        def all(self):
            return [(lot, 100.0)]

    class FakeSession:
        async def execute(self, _query):
            return Result()

        async def scalar(self, _query):
            return None

    observed_at = ARRIVAL - timedelta(minutes=2)

    async def current_occupancies(_session, lot_ids, _at, now=None):
        assert lot_ids == [lot.id]
        assert now == ARRIVAL
        return {
            lot.id: OccupancyReading(
                status=LotStatus.AVAILABLE,
                confidence=1.0,
                source="live",
                is_stale=False,
                freshness_minutes=2,
                observed_at=observed_at,
                fetched_at=observed_at,
            )
        }

    async def drive(_user_id, _origin, _destination, _departure):
        return 900

    async def walk(_user_id, _origin, _destination):
        return (300, 450.0)

    monkeypatch.setattr(lots_routes, "get_occupancies", current_occupancies)
    monkeypatch.setattr(routing_policy, "drive", drive)
    monkeypatch.setattr(routing_policy, "walk", walk)
    captured: list[prediction_serving.PredictionRequest] = []
    price_windows: list[tuple[datetime, datetime]] = []

    def capture(requests):
        captured.extend(requests)
        if failure == "prediction":
            raise RuntimeError("prediction service unavailable")
        return prediction_serving.predict_availability_batch(requests)

    async def resolve(_session, windows):
        price_windows.extend(windows.values())
        if failure == "pricing":
            raise RuntimeError("tariff database unavailable")
        tariff_record = SimpleNamespace(
            source_name="Synthetic test rate sheet",
            source_url="https://example.com/test-rates",
            verified_at=ARRIVAL,
            collected_at=ARRIVAL,
        )
        return {
            lot_id: (
                Tariff(
                    hourly_agorot=1000,
                    verified=True,
                    source="synthetic-test-source",
                    currency="ILS",
                    billing_unit="hour",
                    billing_increment_minutes=60,
                ),
                tariff_record,
            )
            for lot_id in windows
        }

    monkeypatch.setattr(lots_routes, "predict_availability_batch", capture)
    monkeypatch.setattr(lots_routes, "resolve_tariffs_for_stays", resolve)
    result = await lots_routes.search_v2(
        SearchRequestV2(
            destination=CoordV2(lat=CENTER[0], lon=CENTER[1]),
            origin=CoordV2(lat=CENTER[0] - 0.01, lon=CENTER[1]),
            departure_at=ARRIVAL,
            duration_minutes=60,
        ),
        user=SimpleNamespace(id="candidate-eta-test-user"),
        session=FakeSession(),
    )

    found = result.recommendations[0]
    assert captured[0].lot_id == "a"
    assert captured[0].target_arrival_time == ARRIVAL + timedelta(minutes=15)
    assert captured[0].forecast_issue_time == ARRIVAL
    assert found.parking_arrival_at == captured[0].target_arrival_time
    assert price_windows == [(ARRIVAL + timedelta(minutes=15), ARRIVAL + timedelta(minutes=75))]
    assert found.current_occupancy.status.value == "AVAILABLE"
    assert found.price.total_agorot == (None if failure == "pricing" else 1000)
    assert found.price.tariff_confidence == ("unknown" if failure == "pricing" else "verified")
    assert found.arrival_prediction.availability_probability == (
        None if failure in {"prediction", "shadow"} else 0.56
    )
    assert found.arrival_prediction.validated_for_production is False
    assert found.arrival_prediction.serving_mode == (
        "shadow"
        if failure == "shadow"
        else "unavailable"
        if failure == "prediction"
        else "synthetic"
    )


@pytest.mark.parametrize("canonical_row_in_radius", [True, False])
@pytest.mark.parametrize("explicit_request_id", [False, True])
@pytest.mark.parametrize(
    ("alias_id", "canonical_id", "lot_name"),
    [("tlv_249", "tlv_2000", "שלונסקי"), ("tlv_241", "tlv_2007", "ספיר")],
)
async def test_search_coalesces_identical_requests_and_canonicalizes_before_providers(
    monkeypatch: pytest.MonkeyPatch,
    canonical_row_in_radius: bool,
    explicit_request_id: bool,
    alias_id: str,
    canonical_id: str,
    lot_name: str,
) -> None:
    from types import SimpleNamespace

    from services.public_lots_service.services.occupancy_provider import OccupancyReading
    from services.public_lots_service.services.pricing import Tariff
    from services.public_lots_service.services.search_metrics import search_metrics
    from services.shared.schemas.search_v2 import CoordV2, SearchRequestV2

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return ARRIVAL.astimezone(tz) if tz else ARRIVAL.replace(tzinfo=None)

    monkeypatch.setattr(lots_routes, "datetime", FrozenDateTime)
    monkeypatch.setattr(settings, "SEARCH_V2_CANONICAL_ALIASES_ENABLED", True)
    monkeypatch.setattr(settings, "SEARCH_V2_ROUTING_ENABLED", True)
    monkeypatch.setattr(settings, "PREDICTION_MODE", "disabled")
    canonical = SimpleNamespace(
        id=canonical_id, name=lot_name, lat=CENTER[0], lon=CENTER[1], address="Test address"
    )
    alias = SimpleNamespace(
        id=alias_id, name=lot_name, lat=CENTER[0], lon=CENTER[1], address="Test address"
    )

    class Result:
        def all(self):
            rows = [(alias, 20.0)]
            if canonical_row_in_radius:
                rows.append((canonical, 25.0))
            return rows

    class FakeSession:
        def __init__(self) -> None:
            self.execute_calls = 0

        async def execute(self, _query):
            self.execute_calls += 1
            return Result()

    session = FakeSession()
    occupancy_started = asyncio.Event()
    finish_occupancy = asyncio.Event()
    calls = {"occupancy": 0, "drive": 0, "walk": 0, "prediction": 0, "pricing": 0}

    async def current_occupancies(_session, lot_ids, _at, now=None):
        calls["occupancy"] += 1
        assert lot_ids == [canonical_id]
        occupancy_started.set()
        await finish_occupancy.wait()
        return {
            canonical_id: OccupancyReading(
                status=LotStatus.AVAILABLE,
                confidence=1.0,
                source="live",
                is_stale=False,
                freshness_minutes=2,
                observed_at=ARRIVAL - timedelta(minutes=2),
                fetched_at=ARRIVAL - timedelta(minutes=2),
            )
        }

    async def drive(_user_id, _origin, _destination, _departure):
        calls["drive"] += 1
        return 600

    async def walk(_user_id, _origin, _destination):
        calls["walk"] += 1
        return (300, 400.0)

    def predict(requests):
        calls["prediction"] += 1
        assert [request.lot_id for request in requests] == [canonical_id]
        return prediction_serving.predict_availability_batch(requests)

    async def resolve(_session, windows):
        calls["pricing"] += 1
        assert list(windows) == [canonical_id]
        return {
            "tlv_2000": (
                Tariff(
                    hourly_agorot=1000,
                    verified=True,
                    source="synthetic-test-source",
                    currency="ILS",
                    billing_unit="hour",
                    billing_increment_minutes=60,
                ),
                SimpleNamespace(
                    source_name="Synthetic test rate sheet",
                    source_url="https://example.com/test-rates",
                    verified_at=ARRIVAL,
                    collected_at=ARRIVAL,
                ),
            )
        }

    monkeypatch.setattr(lots_routes, "get_occupancies", current_occupancies)
    monkeypatch.setattr(routing_policy, "drive", drive)
    monkeypatch.setattr(routing_policy, "walk", walk)
    monkeypatch.setattr(lots_routes, "predict_availability_batch", predict)
    monkeypatch.setattr(lots_routes, "resolve_tariffs_for_stays", resolve)
    body = SearchRequestV2(
        destination=CoordV2(lat=CENTER[0], lon=CENTER[1]),
        origin=CoordV2(lat=CENTER[0] - 0.01, lon=CENTER[1]),
        arrival_at=ARRIVAL,
        duration_minutes=60,
    )
    user = SimpleNamespace(
        id=(
            f"search-singleflight-canonical-test-{alias_id}-{canonical_row_in_radius}-"
            f"{explicit_request_id}"
        )
    )
    logical_request_id = (
        f"canonical-{alias_id}-{canonical_row_in_radius}-{explicit_request_id}"
        if explicit_request_id
        else None
    )
    metrics_before = search_metrics.snapshot()

    first = asyncio.create_task(
        lots_routes.search_v2(
            body, user=user, session=session, x_search_request_id=logical_request_id
        )
    )
    await occupancy_started.wait()
    second = asyncio.create_task(
        lots_routes.search_v2(
            body, user=user, session=session, x_search_request_id=logical_request_id
        )
    )
    await asyncio.sleep(0)
    finish_occupancy.set()
    first_result, second_result = await asyncio.gather(first, second)
    retry_result = await lots_routes.search_v2(
        body, user=user, session=session, x_search_request_id=logical_request_id
    )

    assert session.execute_calls == 1
    assert calls == {"occupancy": 1, "drive": 1, "walk": 1, "prediction": 1, "pricing": 1}
    assert retry_result.total_candidates == first_result.total_candidates
    assert first_result.total_candidates == 1
    assert first_result.shortlisted == 1
    assert [item.lot_id for item in first_result.recommendations] == [canonical_id]
    assert [item.lot_id for item in second_result.recommendations] == [canonical_id]
    metrics_after = search_metrics.snapshot()
    assert metrics_after["backend_executions"] - metrics_before.get("backend_executions", 0) == 1
    assert metrics_after["prediction_batches"] - metrics_before.get("prediction_batches", 0) == 1
    assert metrics_after["pricing_batches"] - metrics_before.get("pricing_batches", 0) == 1


async def test_synthetic_0200_forecast_zero_is_preserved_without_current_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from services.public_lots_service.services.occupancy_provider import OccupancyReading
    from services.shared.schemas.search_v2 import CoordV2, SearchRequestV2

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            frozen = datetime(2026, 12, 7, 22, 0, tzinfo=UTC)
            return frozen.astimezone(tz) if tz else frozen.replace(tzinfo=None)

    monkeypatch.setattr(lots_routes, "datetime", FrozenDateTime)
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "synthetic_demo")
    monkeypatch.setattr(prediction_serving, "_synthetic_probability", lambda _lot_id: 0.0)
    observed_at = datetime(2026, 12, 7, 21, 58, tzinfo=UTC)
    lot = SimpleNamespace(
        id="synthetic-candidate-b",
        name="Fixture lot",
        lat=CENTER[0],
        lon=CENTER[1],
        address=None,
    )

    class Result:
        def all(self):
            return [(lot, 100.0)]

    class FakeSession:
        async def execute(self, _query):
            return Result()

        async def scalar(self, _query):
            return None

    async def current_occupancies(_session, lot_ids, _at, now=None):
        assert lot_ids == [lot.id]
        assert now == datetime(2026, 12, 7, 22, 0, tzinfo=UTC)
        return {
            lot.id: OccupancyReading(
                status=LotStatus.AVAILABLE,
                confidence=1.0,
                source="live",
                is_stale=False,
                freshness_minutes=2,
                observed_at=observed_at,
                fetched_at=observed_at,
            )
        }

    monkeypatch.setattr(lots_routes, "get_occupancies", current_occupancies)
    target = datetime(2026, 12, 8, 2, 0, tzinfo=ZoneInfo("Asia/Jerusalem"))
    result = await lots_routes.search_v2(
        SearchRequestV2(
            destination=CoordV2(lat=CENTER[0], lon=CENTER[1]),
            departure_at=datetime(2026, 12, 8, 0, 0, tzinfo=ZoneInfo("Asia/Jerusalem")),
            arrival_at=target,
            duration_minutes=60,
        ),
        user=SimpleNamespace(id="synthetic-test-user"),
        session=FakeSession(),
    )
    found = result.recommendations[0]
    assert found.parking_arrival_at == target
    assert found.arrival_prediction.availability_probability == 0.0
    assert found.arrival_prediction.issued_at == datetime(2026, 12, 7, 22, 0, tzinfo=UTC)
    assert found.current_occupancy.status.value == "AVAILABLE"
    assert found.arrival_prediction.validated_for_production is False


async def test_current_status_is_estimated_from_history_when_no_live_reading_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from services.public_lots_service.services.occupancy_provider import OccupancyReading
    from services.shared.schemas.search_v2 import CoordV2, SearchRequestV2

    lot = SimpleNamespace(
        id="no-live-lot", name="Fixture lot", lat=CENTER[0], lon=CENTER[1], address=None
    )

    class Result:
        def all(self):
            return [(lot, 100.0)]

    class FakeSession:
        async def execute(self, _query):
            return Result()

        async def scalar(self, _query):
            return None

    async def current_occupancies(_session, lot_ids, _at, now=None):
        return {
            lot.id: OccupancyReading(
                status=LotStatus.UNKNOWN,
                confidence=0.0,
                source="unknown",
                is_stale=False,
                freshness_minutes=None,
                observed_at=None,
                fetched_at=None,
            )
        }

    async def history(_lot_id, _at):
        return SimpleNamespace(status=LotStatus.FULL)

    monkeypatch.setattr(lots_routes, "get_occupancies", current_occupancies)
    monkeypatch.setattr(lots_routes, "get_historical_evidence", history)
    now = datetime.now(UTC)
    result = await lots_routes.search_v2(
        SearchRequestV2(
            destination=CoordV2(lat=CENTER[0], lon=CENTER[1]),
            departure_at=now,
            arrival_at=now + timedelta(minutes=20),
            duration_minutes=60,
        ),
        user=SimpleNamespace(id="estimate-test-user"),
        session=FakeSession(),
    )
    current = result.recommendations[0].current_occupancy
    assert current.status.value == "FULL"
    assert current.source.value == "forecast"
    assert current.observed_at is None
    assert current.is_stale is False


async def test_0200_search_uses_candidate_predictions_and_verified_database_tariffs(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from services.shared.schemas.search_v2 import CoordV2, SearchRequestV2

    issue = datetime(2026, 12, 7, 22, 0, tzinfo=UTC)
    arrival = issue + timedelta(hours=2)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return issue.astimezone(tz) if tz else issue.replace(tzinfo=None)

    monkeypatch.setattr(lots_routes, "datetime", FrozenDateTime)
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "synthetic_demo")
    monkeypatch.setattr(
        prediction_serving,
        "_synthetic_probability",
        lambda lot_id: 0.0 if lot_id == "lot-a" else 0.9,
    )
    for lot_id, status, rate in (
        ("lot-a", LotStatus.AVAILABLE, 1000),
        ("lot-b", LotStatus.FULL, 2000),
    ):
        await add_lot(db_session, lot_id, *CENTER)
        observed_at = issue - timedelta(minutes=2)
        db_session.add(
            OccupancySnapshot(
                lot_id=lot_id,
                observed_at=observed_at,
                fetched_at=observed_at,
                status=status,
                confidence=1.0,
                source="live",
            )
        )
        await upsert_tariff(
            db_session,
            lot_id=lot_id,
            source_name="Synthetic verified test tariff",
            source_url="https://example.com/test-tariffs",
            effective_from=date(2026, 12, 7),
            effective_until=date(2026, 12, 31),
            verification_status="verified",
            verified_at=issue,
            raw_source_text=f"Synthetic test rate: {rate} agorot per hour",
            rules=[{"type": "hourly", "amount_agorot": rate, "increment_minutes": 60}],
        )
    await db_session.flush()

    result = await lots_routes.search_v2(
        SearchRequestV2(
            destination=CoordV2(lat=CENTER[0], lon=CENTER[1]),
            arrival_at=arrival,
            duration_minutes=120,
            routing_enabled=False,
        ),
        user=SimpleNamespace(id="0200-test-user"),
        session=db_session,
    )

    by_id = {candidate.lot_id: candidate for candidate in result.recommendations}
    assert by_id["lot-a"].current_occupancy.status == "AVAILABLE"
    assert by_id["lot-a"].arrival_prediction.availability_probability == 0.0
    assert by_id["lot-a"].price.total_agorot == 2000
    assert by_id["lot-b"].current_occupancy.status == "FULL"
    assert by_id["lot-b"].arrival_prediction.availability_probability == 0.9
    assert by_id["lot-b"].price.total_agorot == 4000


@pytest.mark.parametrize(
    ("arrival", "exit_at", "minutes", "agorot", "midnight", "weekend"),
    [
        ("2030-01-01T08:00:00Z", "2030-01-01T08:59:00Z", 59, 700, False, False),
        ("2030-01-01T08:00:00Z", "2030-01-01T09:00:00Z", 60, 700, False, False),
        ("2030-01-01T08:00:00Z", "2030-01-01T09:00:01Z", 61, 1400, False, False),
        ("2030-01-03T21:30:00Z", "2030-01-03T22:30:00Z", 60, 700, True, True),
        ("2030-03-29T01:30:00+02:00", "2030-03-29T03:30:00+03:00", 60, 700, False, True),
    ],
)
async def test_price_quote_agrees_with_search_on_elapsed_time_and_budget(
    authed_client: httpx.AsyncClient,
    search: Search,
    db_session: AsyncSession,
    verified_tariffs: Callable[[AsyncSession, int], Awaitable[None]],
    arrival: str,
    exit_at: str,
    minutes: int,
    agorot: int,
    midnight: bool,
    weekend: bool,
) -> None:
    await lot(db_session, 10.0)
    await verified_tariffs(db_session, 700)
    interval = {"arrival_at": arrival, "exit_at": exit_at}

    quote = await authed_client.post(
        "/v1/pricing/quote", json={"lot_or_listing_id": "a", **interval}
    )
    selected_version_quote = await authed_client.post(
        "/v1/pricing/quote",
        json={"lot_or_listing_id": "a", "tariff_version": 1, **interval},
    )
    unavailable_version_quote = await authed_client.post(
        "/v1/pricing/quote",
        json={"lot_or_listing_id": "a", "tariff_version": 99, **interval},
    )
    matches = await search(**interval, max_total_agorot=agorot)

    assert (
        quote.status_code
        == selected_version_quote.status_code
        == unavailable_version_quote.status_code
        == matches.status_code
        == 200
    )
    body = quote.json()
    assert body["duration_minutes"] == minutes
    assert body["total_agorot"] == agorot
    assert body["billing_policy"] == "hourly"
    assert body["tariff_source_url"] == "https://example.com/synthetic-rates"
    assert body["tariff_verified_at"] == "2026-12-07T00:00:00Z"
    assert body["applied_tariff_rules"]
    assert body["limitations"] == [
        "No user-specific discount is included.",
        "Tax treatment is not stated in the source.",
    ]
    assert selected_version_quote.json()["total_agorot"] == agorot
    assert unavailable_version_quote.json()["total_agorot"] is None
    assert unavailable_version_quote.json()["calculation_status"] == "unavailable"
    assert body["spans_midnight"] is midnight
    assert body["spans_weekend"] is weekend
    (match,) = matches.json()["recommendations"]
    assert match["price"]["total_agorot"] == agorot
    assert match["price"]["tariff_source"] == "Synthetic rate sheet"
    assert match["price"]["tariff_source_url"] == "https://example.com/synthetic-rates"
    assert match["price"]["tariff_verified_at"] == "2026-12-07T00:00:00Z"
    assert match["price"]["applied_tariff_rules"]
    too_expensive = await search(**interval, max_total_agorot=agorot - 1)
    assert too_expensive.json()["recommendations"] == []


async def test_price_quote_treats_placeholder_tariffs_as_unavailable(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await add_lot(db_session, "LOT_1", CENTER[0], CENTER[1], tariff_day=6.0)
    await db_session.commit()

    quote = await authed_client.post(
        "/v1/pricing/quote",
        json={
            "lot_or_listing_id": "LOT_1",
            "arrival_at": ARRIVAL.isoformat(),
            "exit_at": (ARRIVAL + timedelta(hours=2)).isoformat(),
        },
    )

    assert quote.status_code == 200
    assert quote.json()["calculation_status"] == "unavailable"
    assert quote.json()["total_agorot"] is None
    assert quote.json()["billing_policy"] is None


async def test_haarad_published_estimate_matches_quote_and_search_v2(
    authed_client: httpx.AsyncClient,
    search: Search,
    db_session: AsyncSession,
) -> None:
    await lot(db_session, None)
    await upsert_operator(
        db_session,
        operator_id="ahuzot_hahof",
        name="Ahuzot HaHof",
        website_url="https://www.ahuzot.co.il",
    )
    await upsert_tariff(
        db_session,
        lot_id="a",
        operator_id="ahuzot_hahof",
        source_name="Ahuzot HaHof operator page",
        source_url="https://www.ahuzot.co.il/parking/parkingdetails/?id=16",
        effective_from=None,
        effective_until=None,
        verification_status="unverified",
        collected_at=datetime(2026, 12, 9, 12, tzinfo=UTC),
        raw_source_text="HaArad: ILS 24/hour by actual minutes; entry tariff continues after 18:00; evening entry ILS 36; 15 minutes free. Entrance signage controls.",
        rules=[
            {
                "type": "hourly_window",
                "amount_agorot": 2400,
                "weekdays": [6, 0, 1, 2, 3],
                "start_local": "07:00",
                "end_local": "18:00",
                "billing": "actual_minutes",
                "continues_after_end": True,
            },
            {
                "type": "fixed_entry_window",
                "amount_agorot": 3600,
                "weekdays": [6, 0, 1, 2, 3],
                "start_local": "18:00",
                "end_local": "07:00",
                "overnight": True,
                "valid_until_local": "07:00",
            },
            {"type": "free_stay", "minutes": 15},
        ],
        discount_conditions=[
            {"type": "resident_discount", "percent": 75, "eligibility": "Tel Aviv-Yafo residents"}
        ],
    )
    await upsert_tariff(
        db_session,
        lot_id="a",
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        effective_from=None,
        effective_until=None,
        verification_status="unverified",
        collected_at=datetime(2026, 12, 9, 12, tzinfo=UTC),
        raw_source_text="Undated GIS text: first hour ILS 16, quarter hours ILS 4, evening entry ILS 24.",
        rules=[{"type": "gis_legacy_tariff", "amount_agorot": 1600}],
    )
    await db_session.commit()

    arrival = datetime(2030, 1, 2, 10, tzinfo=ZoneInfo("Asia/Jerusalem"))
    exit_at = arrival + timedelta(hours=2)
    quote = await authed_client.post(
        "/v1/pricing/quote",
        json={
            "lot_or_listing_id": "a",
            "arrival_at": arrival.isoformat(),
            "exit_at": exit_at.isoformat(),
        },
    )
    search_result = await search(arrival_at=arrival.isoformat(), exit_at=exit_at.isoformat())

    assert quote.status_code == search_result.status_code == 200
    quote_body = quote.json()
    assert quote_body["total_agorot"] == 4800
    assert quote_body["calculation_status"] == "estimated"
    assert quote_body["tariff_confidence"] == "published_estimate"
    assert quote_body["tariff_effective_from"] is None
    assert quote_body["tariff_verified_at"] is None
    assert quote_body["tariff_observed_at"] == "2026-12-09T12:00:00Z"
    assert any("GIS" in limitation for limitation in quote_body["limitations"])
    (recommendation,) = search_result.json()["recommendations"]
    assert recommendation["price"]["total_agorot"] == quote_body["total_agorot"]
    assert recommendation["price"]["status"] == quote_body["calculation_status"]
    assert recommendation["price"]["tariff_confidence"] == quote_body["tariff_confidence"]


async def test_hourly_estimate_grid_is_labeled_in_quote_and_search_v2(
    search: Search, db_session: AsyncSession, authed_client: httpx.AsyncClient
) -> None:
    await lot(db_session, None)
    await upsert_tariff(
        db_session,
        lot_id="a",
        source_name="Manual hourly estimate grid",
        source_url="https://example.org/hourly-estimate",
        effective_from=None,
        effective_until=None,
        verification_status="unverified",
        collected_at=datetime(2026, 12, 11, 12, tzinfo=UTC),
        raw_source_text="Derived one-hour estimates; not a verified tariff.",
        rules=[
            {
                "type": "hourly_estimate_grid",
                "currency": "ILS",
                "timezone": "Asia/Jerusalem",
                "duration_minutes": 60,
                "amounts_agorot_by_local_hour": [0] + [1500] * 23,
                "status": "estimated",
                "limitations": ["One-hour estimate only; longer stays are unavailable."],
            }
        ],
    )
    await db_session.commit()
    arrival = datetime(2030, 1, 2, 10, 0, tzinfo=ZoneInfo("Asia/Jerusalem"))

    quote = await authed_client.post(
        "/v1/pricing/quote",
        json={
            "lot_or_listing_id": "a",
            "arrival_at": arrival.isoformat(),
            "exit_at": (arrival + timedelta(hours=1)).isoformat(),
        },
    )
    search_result = await search(arrival_at=arrival.isoformat(), duration_minutes=60)

    assert quote.status_code == search_result.status_code == 200
    quote_body = quote.json()
    assert quote_body["calculation_status"] == "estimated"
    assert quote_body["tariff_confidence"] == "published_estimate"
    assert quote_body["total_agorot"] == 1500
    (recommendation,) = search_result.json()["recommendations"]
    assert recommendation["price"]["status"] == "estimated"
    assert recommendation["price"]["tariff_confidence"] == "published_estimate"
    assert recommendation["price"]["total_agorot"] == 1500


async def test_unknown_price_alternatives_require_opt_in_and_do_not_include_over_budget(
    search: Search,
    db_session: AsyncSession,
    verified_tariffs: Callable[[AsyncSession, int], Awaitable[None]],
) -> None:
    await lot(db_session, 20.0)
    await verified_tariffs(db_session, 2000)
    await add_lot(db_session, "unknown-price", CENTER[0], CENTER[1], tariff_day=0.0)
    await db_session.commit()

    strict = (await search(**stay(), max_total_agorot=0)).json()
    alternatives = (
        await search(**stay(), max_total_agorot=0, include_unknown_price_alternatives=True)
    ).json()

    assert strict["unknown_price_alternatives"] == strict["recommendations"] == []
    assert alternatives["recommendations"] == []
    (unknown,) = alternatives["unknown_price_alternatives"]
    assert unknown["lot_id"] == "unknown-price"
    assert unknown["price"]["status"] == "unavailable"
    assert unknown["price"]["total_agorot"] is None
