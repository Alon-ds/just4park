"""The Dizengoff 95 demo lot: record, visibility flag, demo tariff."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.demo_lot import DEMO_LOT, seed_demo_lot
from services.shared.config import Settings, settings
from services.shared.geo import bounding_box
from services.shared.models import LotStatus, ParkingTariff, PublicLot
from tests.public_lots_service.conftest import add_lot, add_snapshot

SQUARE = {"lat": 32.0777, "lon": 34.7745}


@pytest.fixture(autouse=True)
def demo_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "DEMO_LOT_ENABLED", True)
    monkeypatch.setattr(settings, "GIS_S3_LATEST_ENABLED", False)


async def search(client: httpx.AsyncClient, **body: object) -> dict:
    request = {"destination": SQUARE, "radius_m": 500, "routing_enabled": False, **body}
    r = await client.post("/v1/lots/search/v2", json=request)
    assert r.status_code == 200, r.text
    return r.json()


def ids(response: dict) -> list[str]:
    return [lot["lot_id"] for lot in response["recommendations"]]


def test_flag_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEMO_LOT_ENABLED", raising=False)
    assert Settings(_env_file=None).DEMO_LOT_ENABLED is False


def test_lot_is_on_the_square_and_named_as_a_demo() -> None:
    min_lat, max_lat, min_lon, max_lon = bounding_box(SQUARE["lat"], SQUARE["lon"], 250)
    assert min_lat < DEMO_LOT.lat < max_lat and min_lon < DEMO_LOT.lon < max_lon
    assert "הדמיה" in DEMO_LOT.name


async def test_seed_is_idempotent(db_session: AsyncSession) -> None:
    for _ in range(3):
        await seed_demo_lot(db_session)
    assert await db_session.scalar(select(func.count()).select_from(PublicLot)) == 1
    assert await db_session.scalar(select(func.count()).select_from(ParkingTariff)) == 1
    lot = await db_session.get(PublicLot, DEMO_LOT.id)
    assert lot is not None
    assert (lot.name, lot.address, lot.capacity) == (DEMO_LOT.name, DEMO_LOT.address, 500)
    # Nothing was counted yet, so nothing is claimed.
    assert lot.occupied_count is None and lot.status == LotStatus.UNKNOWN


async def test_seed_does_not_reset_counts_already_synced(db_session: AsyncSession) -> None:
    await seed_demo_lot(db_session)
    lot = await db_session.get(PublicLot, DEMO_LOT.id)
    assert lot is not None
    lot.capacity, lot.occupied_count, lot.status = 513, 326, LotStatus.AVAILABLE
    await db_session.commit()
    await seed_demo_lot(db_session)
    await db_session.refresh(lot)
    assert (lot.capacity, lot.occupied_count) == (513, 326)


async def test_present_within_the_radius_and_absent_beyond_it(
    db_session: AsyncSession, authed_client: httpx.AsyncClient
) -> None:
    await seed_demo_lot(db_session)
    assert ids(await search(authed_client)) == [DEMO_LOT.id]
    assert ids(await search(authed_client, radius_m=100)) == []


async def test_flag_off_hides_the_record_everywhere(
    db_session: AsyncSession, authed_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await seed_demo_lot(db_session)
    await add_lot(db_session, "real", SQUARE["lat"], SQUARE["lon"])
    await db_session.commit()
    monkeypatch.setattr(settings, "DEMO_LOT_ENABLED", False)
    response = await search(authed_client)
    assert ids(response) == ["real"] and response["total_candidates"] == 1
    v1 = await authed_client.get("/v1/lots/search", params={**SQUARE, "radius_m": 500})
    assert [lot["id"] for lot in v1.json()["lots"]] == ["real"]
    assert (await authed_client.get(f"/v1/lots/{DEMO_LOT.id}")).status_code == 404
    now = datetime.now(UTC)
    quote = await authed_client.get(
        f"/v1/lots/{DEMO_LOT.id}/price",
        params={"arrival_at": now.isoformat(), "exit_at": (now + timedelta(hours=1)).isoformat()},
    )
    assert quote.status_code == 404


@pytest.mark.parametrize(
    ("minutes", "agorot"), [(60, 2400), (61, 4800), (600, 9000), (1440, 9000), (1500, 11400)]
)
async def test_tariff_is_an_estimate_marked_as_demo(
    db_session: AsyncSession, authed_client: httpx.AsyncClient, minutes: int, agorot: int
) -> None:
    await seed_demo_lot(db_session)
    now = datetime.now(UTC)
    quote = await authed_client.get(
        f"/v1/lots/{DEMO_LOT.id}/price",
        params={
            "arrival_at": now.isoformat(),
            "exit_at": (now + timedelta(minutes=minutes)).isoformat(),
        },
    )
    body = quote.json()
    assert body["total_agorot"] == agorot
    assert body["calculation_status"] == "estimated"
    assert body["tariff_confidence"] != "verified" and body["tariff_verified_at"] is None
    assert "הדמיה" in body["tariff_source"]
    assert any("הדגמה" in rule for rule in body["applied_tariff_rules"])
    assert not any("source-backed" in item for item in body["limitations"])


async def test_search_price_is_a_demo_estimate(
    db_session: AsyncSession, authed_client: httpx.AsyncClient
) -> None:
    await seed_demo_lot(db_session)
    arrival = datetime.now(UTC) + timedelta(minutes=1)
    response = await search(authed_client, arrival_at=arrival.isoformat(), duration_minutes=60)
    price = response["recommendations"][0]["price"]
    assert (price["status"], price["total_agorot"]) == ("estimated", 2400)
    assert "הדמיה" in price["tariff_source"] and price["tariff_verified_at"] is None


async def test_v2_exposes_exact_counts_only_for_lots_that_have_them(
    db_session: AsyncSession, authed_client: httpx.AsyncClient
) -> None:
    from services.public_lots_service.services.demo_lot import Counts, store_counts

    await seed_demo_lot(db_session)
    await store_counts(
        db_session, Counts(free=312, total=500, observed_at=datetime.now(UTC), origin="live")
    )
    await add_lot(db_session, "real", SQUARE["lat"], SQUARE["lon"])
    await add_snapshot(db_session, "real", minutes_ago=1)
    await db_session.commit()
    lots = {lot["lot_id"]: lot for lot in (await search(authed_client))["recommendations"]}
    demo, real = lots[DEMO_LOT.id], lots["real"]
    assert (demo["capacity"], demo["free_spots"], demo["is_demo"]) == (500, 312, True)
    assert demo["current_occupancy"]["status"] == "AVAILABLE"
    assert (real["capacity"], real["free_spots"], real["is_demo"]) == (None, None, False)
    assert real["current_occupancy"]["status"] == "AVAILABLE"


async def test_v2_hides_counts_when_occupancy_is_unknown(
    db_session: AsyncSession, authed_client: httpx.AsyncClient
) -> None:
    await seed_demo_lot(db_session)
    demo = (await search(authed_client))["recommendations"][0]
    assert demo["current_occupancy"]["status"] == "UNKNOWN"
    assert demo["current_occupancy"]["source"] == "none"
    assert demo["capacity"] is None and demo["free_spots"] is None
