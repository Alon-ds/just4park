from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.prediction_service.serving import predict_availability_batch
from services.public_lots_service.routes import lots as lots_routes
from services.public_lots_service.services.gis_client import GISLotRaw
from services.shared.config import settings
from services.shared.models import LotStatus, OccupancySnapshot, PublicLot
from tests.public_lots_service.conftest import CENTER, add_lot, add_snapshot

SEARCH = "/v1/lots/search"
SEARCH_V2 = "/v1/lots/search/v2"


@pytest.fixture(autouse=True)
def enable_forecast_for_historical_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "PUBLIC_LOT_FORECASTS_ENABLED", True)


async def test_search_returns_lots_within_radius(authed_client: httpx.AsyncClient, seeded_lots):
    resp = await authed_client.get(
        SEARCH, params={"lat": CENTER[0], "lon": CENTER[1], "radius_m": 1000}
    )
    assert resp.status_code == 200
    body = resp.json()
    lots = body["lots"]
    assert body["partial_error"] is None
    assert {lot["id"] for lot in lots} == {"near", "mid", "edge"}  # edge is ~970 m away
    assert all(lot["distance_m"] <= 1000 for lot in lots)
    assert "far" not in {lot["id"] for lot in lots}
    assert lots == sorted(lots, key=lambda lot: lot["score"], reverse=True)
    assert all(lot["city"] == "tel_aviv" for lot in lots)


async def test_search_ranks_cheap_available_near_first(
    authed_client: httpx.AsyncClient, seeded_lots
):
    resp = await authed_client.get(
        SEARCH, params={"lat": CENTER[0], "lon": CENTER[1], "radius_m": 2000}
    )
    lots = resp.json()["lots"]
    # near: LIMITED, cheapest, closest; mid: AVAILABLE but pricey. Verify exact score for "near".
    near = next(lot for lot in lots if lot["id"] == "near")
    expected = (
        0.35 * 0.5 + 0.25 * (1 - 10 / 30) + 0.25 * (1 - near["distance_m"] / 2000) + 0.15 * 0.5
    )
    assert abs(near["score"] - expected) < 1e-6
    assert near["source"] == "live" and near["is_stale"] is False and near["confidence"] == 1.0
    assert near["observed_at"] is not None and near["fetched_at"] is not None


async def test_search_marks_stale_snapshot(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
):
    await add_lot(db_session, "stale", CENTER[0], CENTER[1])
    await add_lot(db_session, "fresh", CENTER[0], CENTER[1] + 0.001)
    await add_snapshot(db_session, "stale", minutes_ago=11)
    await add_snapshot(db_session, "fresh", minutes_ago=1)
    await db_session.commit()
    resp = await authed_client.get(SEARCH, params={"lat": CENTER[0], "lon": CENTER[1]})
    by_id = {lot["id"]: lot for lot in resp.json()["lots"]}
    assert by_id["stale"]["is_stale"] is True
    assert by_id["stale"]["freshness_minutes"] >= 10
    assert by_id["fresh"]["is_stale"] is False


async def test_search_city_filter_and_validation(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
):
    await add_lot(db_session, "tlv", CENTER[0], CENTER[1])
    await add_lot(db_session, "hfa", CENTER[0], CENTER[1], city="haifa")
    await db_session.commit()
    resp = await authed_client.get(SEARCH, params={"lat": CENTER[0], "lon": CENTER[1]})
    assert [lot["id"] for lot in resp.json()["lots"]] == ["tlv"]
    resp = await authed_client.get(
        SEARCH, params={"lat": CENTER[0], "lon": CENTER[1], "city": "haifa"}
    )
    assert [lot["id"] for lot in resp.json()["lots"]] == ["hfa"]
    for bad in (
        {"lat": 91, "lon": 0},
        {"lat": 0, "lon": 181},
        {"lat": 0, "lon": 0, "radius_m": 0},
        {"lat": 0, "lon": 0, "radius_m": 5001},
    ):
        r = await authed_client.get(SEARCH, params=bad)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "VALIDATION"


async def test_search_requires_jwt(anon_client: httpx.AsyncClient):
    resp = await anon_client.get(SEARCH, params={"lat": 32, "lon": 34})
    assert resp.status_code == 401
    health = (await anon_client.get("/health")).json()
    assert health["service"] == "public-lots-service"
    assert health["status"] in ("ok", "degraded")


async def test_get_lot(authed_client: httpx.AsyncClient, seeded_lots):
    resp = await authed_client.get("/v1/lots/near")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "near" and body["status"] == "LIMITED" and body["source"] == "live"
    assert body["tariff_day"] == 10 and body["distance_m"] is None and body["score"] is None
    missing = await authed_client.get("/v1/lots/nope")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


async def test_ingest_requires_internal_key(anon_client: httpx.AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "s3cret")
    assert (await anon_client.post("/v1/lots/ingest")).status_code == 401
    r = await anon_client.post("/v1/lots/ingest", headers={"X-Internal-Key": "wrong"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "")
    r = await anon_client.post("/v1/lots/ingest", headers={"X-Internal-Key": ""})
    assert r.status_code == 401


async def test_ingest_upserts_lots_and_snapshots(
    anon_client: httpx.AsyncClient, db_session: AsyncSession, monkeypatch
):
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "s3cret")
    provider_now = datetime.now(UTC).astimezone(ZoneInfo("Asia/Jerusalem")).replace(tzinfo=UTC)
    observed_at = int(provider_now.timestamp() * 1000)
    raws = [
        GISLotRaw(
            "1",
            "Dizengoff Center",
            32.075,
            34.775,
            LotStatus.AVAILABLE,
            18.0,
            9.0,
            observed_at=observed_at,
        ),
        GISLotRaw(
            "2",
            "Gordon",
            32.081,
            34.769,
            LotStatus.UNKNOWN,
            None,
            None,
            observed_at=observed_at,
        ),
    ]

    async def fake_fetch() -> list[GISLotRaw]:
        return raws

    monkeypatch.setattr(lots_routes, "fetch_layer_970", fake_fetch)
    headers = {"X-Internal-Key": "s3cret"}
    r1 = await anon_client.post("/v1/lots/ingest", headers=headers)
    assert r1.status_code == 200
    assert r1.json() == {"lots_upserted": 2, "snapshots_created": 2, "forecast_bins": 0}
    raws[0] = GISLotRaw(
        "1",
        "Dizengoff Center 2",
        32.075,
        34.775,
        LotStatus.FULL,
        20.0,
        9.0,
        observed_at=observed_at,
    )
    await anon_client.post("/v1/lots/ingest", headers=headers)

    assert await db_session.scalar(select(func.count()).select_from(PublicLot)) == 2
    assert await db_session.scalar(select(func.count()).select_from(OccupancySnapshot)) == 4
    lot = await db_session.get(PublicLot, "tlv_1")
    assert lot is not None
    await db_session.refresh(lot)
    assert lot.name == "Dizengoff Center 2" and lot.status == LotStatus.FULL
    assert lot.tariff_day == 20.0 and lot.city == "tel_aviv"
    unknown = (
        (
            await db_session.execute(
                select(OccupancySnapshot).where(OccupancySnapshot.lot_id == "tlv_2")
            )
        )
        .scalars()
        .first()
    )
    assert unknown is not None and unknown.confidence == 0.0 and unknown.source == "live"
    assert datetime.now(UTC) - unknown.fetched_at < timedelta(minutes=1)


async def test_stale_available_ranks_below_fresh_available(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
):
    # The stale lot is closer, so without decay it would win.
    await add_lot(db_session, "stale", CENTER[0], CENTER[1])
    await add_lot(db_session, "fresh", CENTER[0], CENTER[1] + 0.002)
    await add_snapshot(db_session, "stale", minutes_ago=30)
    await add_snapshot(db_session, "fresh", minutes_ago=1)
    await db_session.commit()
    resp = await authed_client.get(SEARCH, params={"lat": CENTER[0], "lon": CENTER[1]})
    lots = resp.json()["lots"]
    assert [lot["id"] for lot in lots] == ["fresh", "stale"]
    assert lots[1]["is_stale"] is True


async def test_missing_tariff_is_neutral_not_best(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
):
    await add_lot(db_session, "free", CENTER[0], CENTER[1], tariff_day=None)
    await add_lot(db_session, "cheap", CENTER[0], CENTER[1], tariff_day=10)
    await add_lot(db_session, "pricey", CENTER[0], CENTER[1], tariff_day=40)
    for lot_id in ("free", "cheap", "pricey"):
        await add_snapshot(db_session, lot_id, minutes_ago=1)
    await db_session.commit()
    resp = await authed_client.get(SEARCH, params={"lat": CENTER[0], "lon": CENTER[1]})
    score = {lot["id"]: lot["score"] for lot in resp.json()["lots"]}
    assert score["cheap"] > score["free"] > score["pricey"]
    # price_norm: cheap 10/40, missing 0.5 (excluded from the max), pricey 1.0
    assert abs((score["cheap"] - score["free"]) - 0.25 * (0.5 - 0.25)) < 1e-6


async def test_ingest_rejects_non_ascii_key_with_401(anon_client: httpx.AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "secret")
    resp = await anon_client.post(
        "/v1/lots/ingest", headers={b"X-Internal-Key": "sécret".encode("latin-1")}
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHENTICATED"


async def _stat_for(session: AsyncSession, lot_id: str, avg: float, when: datetime) -> None:
    from zoneinfo import ZoneInfo

    from services.shared.models import LotStat

    local = when.astimezone(ZoneInfo("Asia/Jerusalem"))
    session.add(
        LotStat(
            lot_id=lot_id,
            day_of_week=local.weekday(),
            hour=local.hour,
            avg_occupancy=avg,
            sample_count=30,
        )
    )


async def test_search_uses_forecast_when_only_snapshot_is_unknown(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
):
    await add_lot(db_session, "u", CENTER[0], CENTER[1])
    await add_snapshot(db_session, "u", minutes_ago=1, status=LotStatus.UNKNOWN, confidence=0.0)
    await _stat_for(db_session, "u", 0.95, datetime.now(UTC))
    await db_session.commit()
    lots = (await authed_client.get(SEARCH, params={"lat": CENTER[0], "lon": CENTER[1]})).json()[
        "lots"
    ]
    assert lots[0]["source"] == "forecast" and lots[0]["status"] == "FULL"


async def test_search_uses_forecast_when_snapshot_is_two_hours_old(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
):
    await add_lot(db_session, "old", CENTER[0], CENTER[1])
    await add_snapshot(db_session, "old", minutes_ago=120)
    await _stat_for(db_session, "old", 0.1, datetime.now(UTC))
    await db_session.commit()
    lots = (await authed_client.get(SEARCH, params={"lat": CENTER[0], "lon": CENTER[1]})).json()[
        "lots"
    ]
    assert lots[0]["source"] == "forecast" and lots[0]["status"] == "AVAILABLE"


async def test_search_with_future_at_uses_forecast_and_get_lot_too(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
):
    await add_lot(db_session, "f", CENTER[0], CENTER[1])
    await add_snapshot(db_session, "f", minutes_ago=1, status=LotStatus.AVAILABLE)
    later = datetime.now(UTC) + timedelta(hours=3)
    await _stat_for(db_session, "f", 0.95, later)
    await db_session.commit()
    params = {"lat": CENTER[0], "lon": CENTER[1]}
    now_lots = (await authed_client.get(SEARCH, params=params)).json()["lots"]
    assert now_lots[0]["source"] == "live"
    future = (await authed_client.get(SEARCH, params={**params, "at": later.isoformat()})).json()
    assert future["lots"][0]["source"] == "forecast"
    assert future["lots"][0]["status"] == "FULL"
    one = await authed_client.get("/v1/lots/f", params={"at": later.isoformat()})
    assert one.json()["source"] == "forecast"
    bad = await authed_client.get(SEARCH, params={**params, "at": "not-a-date"})
    assert bad.status_code == 422
    naive = await authed_client.get(SEARCH, params={**params, "at": "2030-01-01T10:00:00"})
    assert naive.status_code == 422


async def test_search_ten_to_sixty_minutes_still_flagged_stale(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
):
    await add_lot(db_session, "s", CENTER[0], CENTER[1])
    await add_snapshot(db_session, "s", minutes_ago=40)
    await _stat_for(db_session, "s", 0.95, datetime.now(UTC))
    await db_session.commit()
    lot = (await authed_client.get(SEARCH, params={"lat": CENTER[0], "lon": CENTER[1]})).json()[
        "lots"
    ][0]
    assert lot["source"] == "live" and lot["is_stale"] is True


async def test_ingest_with_no_gis_lots_is_502_and_writes_nothing(
    anon_client: httpx.AsyncClient, db_session: AsyncSession, monkeypatch
):
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "s3cret")

    async def empty() -> list[GISLotRaw]:
        return []

    monkeypatch.setattr(lots_routes, "fetch_layer_970", empty)
    r = await anon_client.post("/v1/lots/ingest", headers={"X-Internal-Key": "s3cret"})
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "GIS_UNAVAILABLE"
    assert await db_session.scalar(select(func.count()).select_from(PublicLot)) == 0
    assert await db_session.scalar(select(func.count()).select_from(OccupancySnapshot)) == 0


async def test_search_batches_occupancy_and_forecast_queries(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Adding parking lots must not add one occupancy query per candidate."""
    for lot_id in ("live", "unknown", "expired", "empty"):
        await add_lot(db_session, lot_id, *CENTER)
    await add_snapshot(db_session, "live", minutes_ago=2, status=LotStatus.LIMITED)
    await add_snapshot(
        db_session, "unknown", minutes_ago=1, status=LotStatus.UNKNOWN, confidence=0.0
    )
    await add_snapshot(db_session, "expired", minutes_ago=120)
    now = datetime.now(UTC)
    await _stat_for(db_session, "unknown", 0.95, now)
    await _stat_for(db_session, "expired", 0.1, now)
    await db_session.commit()

    queries: list[str] = []

    def count_occupancy_queries(conn, cursor, statement, params, context, many) -> None:
        sql = statement.lower()
        if "from occupancy_snapshots" in sql or "from lot_stats" in sql:
            queries.append(sql)

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count_occupancy_queries)
    try:
        response = await authed_client.get(SEARCH, params={"lat": CENTER[0], "lon": CENTER[1]})
    finally:
        event.remove(engine, "before_cursor_execute", count_occupancy_queries)

    assert response.status_code == 200
    by_id = {lot["id"]: lot for lot in response.json()["lots"]}
    assert (by_id["live"]["source"], by_id["live"]["status"]) == ("live", "LIMITED")
    assert (by_id["unknown"]["source"], by_id["unknown"]["status"]) == (
        "forecast",
        "FULL",
    )
    assert (by_id["expired"]["source"], by_id["expired"]["status"]) == (
        "forecast",
        "AVAILABLE",
    )
    assert (by_id["empty"]["source"], by_id["empty"]["status"]) == ("none", "UNKNOWN")
    assert len(queries) == 2
    assert sum("from occupancy_snapshots" in query for query in queries) == 1
    assert sum("from lot_stats" in query for query in queries) == 1


async def test_search_v2_uses_candidate_specific_arrival_for_occupancy(
    authed_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Routing results determine each candidate's target time before occupancy lookup."""
    await add_lot(db_session, "candidate-a", CENTER[0], CENTER[1])
    await add_lot(db_session, "candidate-b", CENTER[0], CENTER[1] + 0.001)
    await db_session.commit()

    departure = datetime.now(UTC).replace(microsecond=0) + timedelta(minutes=5)
    arrivals: dict[str, datetime] = {}
    current_lookup_time: list[datetime] = []
    prediction_targets: dict[str, datetime] = {}

    async def fake_drive(_user_id, _origin, destination, _departure):
        return 600 if destination[1] == CENTER[1] else 1200

    async def fake_walk(_user_id, _origin, _destination):
        return 180

    async def fake_occupancies(_session, lot_ids, at, now=None):
        current_lookup_time.append(at)
        assert now == at
        assert at != departure + timedelta(seconds=600)
        for lot_id in lot_ids:
            arrivals[lot_id] = departure + timedelta(
                seconds=600 if lot_id == "candidate-a" else 1200
            )
        return {
            lot_id: lots_routes.OccupancyReading(
                status=LotStatus.AVAILABLE,
                confidence=1.0,
                source="live",
                is_stale=False,
                freshness_minutes=1.0,
                observed_at=at - timedelta(minutes=1),
            )
            for lot_id in lot_ids
        }

    def fake_predictions(requests):
        prediction_targets.update(
            {request.lot_id: request.target_arrival_time for request in requests}
        )
        return predict_availability_batch(requests)

    monkeypatch.setattr(lots_routes.settings, "SEARCH_V2_ROUTING_ENABLED", True)
    monkeypatch.setattr(lots_routes.settings, "PREDICTION_MODE", "synthetic_demo")
    monkeypatch.setattr(lots_routes.routing_policy, "drive", fake_drive)
    monkeypatch.setattr(lots_routes.routing_policy, "walk", fake_walk)
    occupancy = AsyncMock(side_effect=fake_occupancies)
    monkeypatch.setattr(lots_routes, "get_occupancies", occupancy)
    monkeypatch.setattr(lots_routes, "predict_availability_batch", fake_predictions)

    response = await authed_client.post(
        SEARCH_V2,
        json={
            "origin": {"lat": CENTER[0] - 0.01, "lon": CENTER[1]},
            "destination": {"lat": CENTER[0], "lon": CENTER[1]},
            "departure_at": departure.isoformat(),
            "duration_minutes": 60,
            "radius_m": 1000,
        },
    )

    assert response.status_code == 200, response.text
    assert arrivals == {
        "candidate-a": departure + timedelta(seconds=600),
        "candidate-b": departure + timedelta(seconds=1200),
    }
    assert occupancy.await_count == 1
    assert len(current_lookup_time) == 1
    assert prediction_targets == arrivals
    for item in response.json()["recommendations"]:
        assert item["parking_arrival_at"] == arrivals[item["lot_id"]].isoformat().replace(
            "+00:00", "Z"
        )
        assert item["arrival_prediction"]["target_arrival_at"] == arrivals[
            item["lot_id"]
        ].isoformat().replace("+00:00", "Z")
        assert item["arrival_prediction"]["status"] == "synthetic_demo"
        assert item["arrival_prediction"]["issued_at"] == current_lookup_time[
            0
        ].isoformat().replace("+00:00", "Z")
        assert item["arrival_prediction"]["horizon_minutes"] == round(
            (arrivals[item["lot_id"]] - current_lookup_time[0]).total_seconds() / 60
        )
        expected_model_horizon = 15 if item["lot_id"] == "candidate-a" else None
        assert item["arrival_prediction"]["model_horizon_minutes"] == expected_model_horizon
        assert item["arrival_prediction"]["source"] == "synthetic_fixture"
        assert item["arrival_prediction"]["limitations"]
        assert item["availability"]["observed_at"] == (
            current_lookup_time[0] - timedelta(minutes=1)
        ).isoformat().replace("+00:00", "Z")
        assert item["current_occupancy"]["status"] == "AVAILABLE"
        assert item["current_occupancy"]["source"] == "live"
        assert item["current_occupancy"]["observed_at"] == item["availability"]["observed_at"]
        assert item["arrival_forecast"] == item["arrival_prediction"]


async def test_shadow_forecast_is_hidden_from_search_response(
    authed_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await add_lot(db_session, "shadow-candidate", CENTER[0], CENTER[1])
    await db_session.commit()

    async def fake_drive(_user_id, _origin, _destination, _departure):
        return 900

    async def fake_walk(_user_id, _origin, _destination):
        return 60

    async def fake_occupancies(_session, lot_ids, at, now=None):
        return {
            lot_id: lots_routes.OccupancyReading(
                status=LotStatus.AVAILABLE,
                confidence=1.0,
                source="live",
                is_stale=False,
                freshness_minutes=1.0,
                observed_at=at - timedelta(minutes=1),
            )
            for lot_id in lot_ids
        }

    monkeypatch.setattr(lots_routes.settings, "SEARCH_V2_ROUTING_ENABLED", True)
    monkeypatch.setattr(lots_routes.settings, "PREDICTION_MODE", "shadow")
    monkeypatch.setattr(lots_routes.settings, "PREDICTION_SHADOW_LEDGER_ENABLED", False)
    monkeypatch.setattr(lots_routes.routing_policy, "drive", fake_drive)
    monkeypatch.setattr(lots_routes.routing_policy, "walk", fake_walk)
    monkeypatch.setattr(lots_routes, "get_occupancies", fake_occupancies)

    response = await authed_client.post(
        SEARCH_V2,
        json={
            "origin": {"lat": CENTER[0] - 0.01, "lon": CENTER[1]},
            "destination": {"lat": CENTER[0], "lon": CENTER[1]},
            "duration_minutes": 60,
            "radius_m": 1000,
        },
    )

    assert response.status_code == 200, response.text
    (candidate,) = response.json()["recommendations"]
    assert candidate["current_occupancy"]["status"] == "AVAILABLE"
    assert candidate["arrival_forecast"]["status"] == "shadow"
    assert candidate["arrival_forecast"]["probability_available"] is None
    assert candidate["arrival_forecast"]["model_version"] == "persistence-baseline-v1"
    assert candidate["arrival_forecast"]["unavailable_reason"] == (
        "shadow estimates are not user-facing"
    )
    assert candidate["arrival_prediction"]["prediction_status"] == "shadow"
    assert candidate["arrival_prediction"]["validated_for_production"] is False


async def test_search_latest_unknown_supersedes_earlier_live(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await add_lot(db_session, "superseded", *CENTER)
    earlier = datetime.now(UTC) - timedelta(minutes=3)
    later = datetime.now(UTC) - timedelta(minutes=1)
    db_session.add_all(
        [
            OccupancySnapshot(
                lot_id="superseded",
                observed_at=earlier,
                fetched_at=earlier,
                status=LotStatus.AVAILABLE,
                confidence=1.0,
                source="live",
            ),
            OccupancySnapshot(
                lot_id="superseded",
                observed_at=later,
                fetched_at=later,
                status=LotStatus.UNKNOWN,
                confidence=0.0,
                source="live",
            ),
        ]
    )
    await db_session.commit()
    response = await authed_client.get(SEARCH, params={"lat": CENTER[0], "lon": CENTER[1]})
    assert response.status_code == 200
    [lot] = response.json()["lots"]
    assert (lot["source"], lot["status"], lot["confidence"]) == (
        "none",
        "UNKNOWN",
        0.0,
    )


async def test_search_future_arrival_skips_snapshots_query(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await add_lot(db_session, "future-query", *CENTER)
    await add_snapshot(db_session, "future-query", minutes_ago=1)
    arrival = datetime.now(UTC) + timedelta(hours=2)
    await _stat_for(db_session, "future-query", 0.95, arrival)
    await db_session.commit()

    queries: list[str] = []

    def count_occupancy_queries(conn, cursor, statement, params, context, many) -> None:
        sql = statement.lower()
        if "from occupancy_snapshots" in sql or "from lot_stats" in sql:
            queries.append(sql)

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count_occupancy_queries)
    try:
        response = await authed_client.get(
            SEARCH, params={"lat": CENTER[0], "lon": CENTER[1], "at": arrival.isoformat()}
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_occupancy_queries)

    assert response.status_code == 200
    assert response.json()["lots"][0]["source"] == "forecast"
    assert len(queries) == 1
    assert "from lot_stats" in queries[0]
