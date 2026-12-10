import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.routes import lots as lots_routes
from services.public_lots_service.services.gis_client import GISLotRaw
from services.public_lots_service.services.tariff_repository import upsert_tariff
from services.shared.config import settings
from services.shared.models import GISArchiveOutbox, LotStatus, OccupancySnapshot, PublicLot
from tests.public_lots_service.conftest import CENTER, add_lot, add_snapshot

SEARCH = "/v1/lots/search"
PRICE = "/v1/lots/{lot_id}/price"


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


async def test_price_endpoint_matches_verified_quote_policy(
    authed_client: httpx.AsyncClient, seeded_lots
):
    params = {"arrival_at": "2026-12-05T10:00:00Z", "exit_at": "2026-12-05T11:01:00Z"}
    response = await authed_client.get(PRICE.format(lot_id="near"), params=params)
    post = await authed_client.post(
        "/v1/pricing/quote", json={"lot_or_listing_id": "near", **params}
    )
    assert response.status_code == post.status_code == 200
    assert response.json()["calculation_status"] == "unavailable"
    assert response.json()["total_agorot"] is None
    assert response.json()["unavailable_reason"] == post.json()["unavailable_reason"]


async def test_price_quote_exposes_verified_tariff_evidence(
    authed_client: httpx.AsyncClient, db_session: AsyncSession, seeded_lots
):
    observed_at = datetime(2026, 12, 4, 12, tzinfo=UTC)
    await upsert_tariff(
        db_session,
        lot_id="near",
        source_name="Official rate sheet",
        source_url="https://example.test/rates",
        effective_from=date(2026, 1, 1),
        effective_until=None,
        verification_status="verified",
        raw_source_text="Hourly rate, ILS 5",
        rules=[{"type": "hourly", "amount_agorot": 500, "increment_minutes": 60}],
        collected_at=observed_at,
        verified_at=observed_at,
    )
    await db_session.commit()
    response = await authed_client.post(
        "/v1/pricing/quote",
        json={
            "lot_or_listing_id": "near",
            "arrival_at": "2026-12-05T10:00:00Z",
            "exit_at": "2026-12-05T11:00:00Z",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["tariff_confidence"] == "verified"
    assert body["tariff_source"] == "Official rate sheet"
    assert body["tariff_observed_at"] == observed_at.isoformat().replace("+00:00", "Z")
    assert body["total_agorot"] == 500


async def test_price_endpoint_returns_unavailable_when_tariff_missing(
    authed_client: httpx.AsyncClient, db_session: AsyncSession
):
    await add_lot(db_session, "no-price", CENTER[0], CENTER[1], tariff_day=None)
    await db_session.commit()
    response = await authed_client.get(
        PRICE.format(lot_id="no-price"),
        params={"arrival_at": "2026-12-05T10:00:00Z", "exit_at": "2026-12-05T11:00:00Z"},
    )
    assert response.status_code == 200
    assert response.json()["calculation_status"] == "unavailable"
    assert response.json()["total_agorot"] is None
    assert response.json()["line_items"] == []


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


async def test_ingest_retry_with_same_cycle_returns_committed_result_without_refetch(
    anon_client: httpx.AsyncClient, db_session: AsyncSession, monkeypatch
):
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "s3cret")
    monkeypatch.setattr(settings, "S3_ARCHIVE_ENABLED", True)
    cycle_id = uuid.uuid4()
    scheduled_at = datetime.now(UTC).isoformat()
    raws = [GISLotRaw("retry-lot", "Retry lot", *CENTER, LotStatus.AVAILABLE)]
    fetch_count = 0

    async def fake_fetch() -> list[GISLotRaw]:
        nonlocal fetch_count
        fetch_count += 1
        if fetch_count > 1:
            raise AssertionError("a committed collection cycle must not be fetched again")
        return raws

    monkeypatch.setattr(lots_routes, "fetch_layer_970", fake_fetch)
    headers = {
        "X-Internal-Key": "s3cret",
        "X-Collection-Cycle-Id": str(cycle_id),
        "X-Scheduled-At": scheduled_at,
    }
    first = await anon_client.post("/v1/lots/ingest", headers=headers)
    retry = await anon_client.post("/v1/lots/ingest", headers=headers)

    assert first.status_code == retry.status_code == 200
    assert retry.json() == first.json()
    assert fetch_count == 1
    assert await db_session.scalar(select(func.count()).select_from(OccupancySnapshot)) == 1
    assert await db_session.scalar(select(func.count()).select_from(GISArchiveOutbox)) == 1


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
    assert lot["source"] == "none" and lot["is_stale"] is True
    assert lot["status"] == LotStatus.UNKNOWN.value
    assert lot["confidence"] == 0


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
