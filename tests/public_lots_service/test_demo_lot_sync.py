"""Live occupancy of the demo lot: simulation, recorded loop, then honestly unknown."""

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services import demo_lot, s3_occupancy_reader
from services.public_lots_service.services.demo_lot import (
    DEMO_LOT,
    TIMELINE_PATH,
    Counts,
    read_counts,
    recorded_counts,
    seed_demo_lot,
    store_counts,
)
from services.public_lots_service.services.occupancy_provider import get_occupancy
from services.shared.config import settings
from services.shared.models import LotStatus, OccupancySnapshot, PublicLot
from tests.public_lots_service.conftest import add_lot, add_snapshot

NOW = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def demo_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "DEMO_LOT_ENABLED", True)
    monkeypatch.setattr(settings, "GIS_S3_LATEST_ENABLED", False)
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "edge-key")


def cv(handler) -> httpx.AsyncClient:  # type: ignore[no-untyped-def]
    return httpx.AsyncClient(base_url="http://cv", transport=httpx.MockTransport(handler))


def live_lot(**overrides: object) -> dict[str, object]:
    lot = {
        "key": "real-lot",
        "status": "live",
        "total": 500,
        "free": 312,
        "updated_at": NOW.timestamp(),
    }
    return {**lot, **overrides}


async def test_live_counts_come_from_the_simulation() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/cv/spots/counts"
        assert request.headers["X-Internal-Key"] == "edge-key"
        return httpx.Response(200, json=[live_lot()])

    async with cv(handler) as client:
        counts = await read_counts(client, NOW)
    assert counts == Counts(free=312, total=500, observed_at=NOW, origin="live")
    assert counts.occupied == 188


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(503),
        httpx.Response(401, json={}),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"unexpected": True}),
        httpx.Response(200, json=[]),
        httpx.Response(200, json=[live_lot(status="stale")]),
        httpx.Response(200, json=[live_lot(free=None, status="starting")]),
        httpx.Response(200, json=[live_lot(total=0, free=0)]),
        httpx.Response(200, json=[live_lot(free=501)]),
        httpx.Response(200, json=[live_lot(updated_at=None)]),
    ],
)
async def test_unusable_live_answer_falls_back_to_the_recorded_loop(
    answer: httpx.Response,
) -> None:
    async with cv(lambda _request: answer) as client:
        counts = await read_counts(client, NOW)
    assert counts is not None and counts.origin == "recorded" and counts.total == 513
    assert counts.observed_at == NOW


async def test_both_sources_down_gives_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def down(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    monkeypatch.setattr(demo_lot, "TIMELINE_PATH", tmp_path / "missing.json")
    async with cv(down) as client:
        assert await read_counts(client, NOW) is None


def test_recorded_loop_moves_with_the_clock_and_wraps() -> None:
    rows = json.loads(TIMELINE_PATH.read_text())["timeline"]
    start = datetime.fromtimestamp(0, UTC)
    seen = {recorded_counts(start + timedelta(seconds=s)).free for s in range(40)}  # type: ignore[union-attr]
    assert len(seen) > 1 and seen <= {free for _, free, _ in rows}


def test_bundled_timeline_is_the_one_the_web_page_plays() -> None:
    web = Path(__file__).resolve().parents[2] / "frontend/public/lot-demo/lot-demo.json"
    assert json.loads(TIMELINE_PATH.read_text()) == json.loads(web.read_text())


async def test_stored_counts_give_normal_live_evidence_in_one_row(
    db_session: AsyncSession,
) -> None:
    await seed_demo_lot(db_session)
    now = datetime.now(UTC)
    for free, expected in [(312, LotStatus.AVAILABLE), (125, LotStatus.LIMITED), (0, "FULL")]:
        await store_counts(db_session, Counts(free, 500, now, "live"))
        reading = await get_occupancy(db_session, DEMO_LOT.id, now)
        assert (reading.status, reading.source, reading.free_spots) == (expected, "live", free)
        assert reading.observed_at == now and reading.is_stale is False
    # The history table must not grow by thousands of demo rows a day.
    rows = (await db_session.scalars(select(OccupancySnapshot))).all()
    assert len(rows) == 1 and rows[0].source == "simulation"
    lot = await db_session.get(PublicLot, DEMO_LOT.id)
    assert lot is not None and (lot.capacity, lot.occupied_count) == (500, 500)


async def test_no_source_means_unknown_not_the_last_number(db_session: AsyncSession) -> None:
    await seed_demo_lot(db_session)
    now = datetime.now(UTC)
    await store_counts(db_session, Counts(312, 500, now, "live"))
    await store_counts(db_session, None)
    reading = await get_occupancy(db_session, DEMO_LOT.id, now)
    assert (reading.status, reading.source, reading.free_spots) == (
        LotStatus.UNKNOWN,
        "none",
        None,
    )
    lot = await db_session.get(PublicLot, DEMO_LOT.id)
    assert lot is not None and lot.occupied_count is None and lot.status == LotStatus.UNKNOWN


async def test_counts_are_read_when_municipal_occupancy_comes_from_s3(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def no_demo_in_s3(_ids, now):  # type: ignore[no-untyped-def]
        return {}

    monkeypatch.setattr(settings, "GIS_S3_LATEST_ENABLED", True)
    monkeypatch.setattr(s3_occupancy_reader, "get_latest_occupancies", no_demo_in_s3)
    await seed_demo_lot(db_session)
    now = datetime.now(UTC)
    await store_counts(db_session, Counts(312, 500, now, "live"))
    reading = await get_occupancy(db_session, DEMO_LOT.id, now)
    assert (reading.source, reading.free_spots) == ("live", 312)


async def test_startup_starts_the_sync_only_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    from services.public_lots_service import main

    started = asyncio.Event()

    async def fake_worker(_factory) -> None:  # type: ignore[no-untyped-def]
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(main, "demo_lot_worker", fake_worker)
    monkeypatch.setattr(settings, "DEMO_LOT_ENABLED", False)
    await main.start_optional_demo_lot()
    assert main._demo_lot_task is None
    monkeypatch.setattr(settings, "DEMO_LOT_ENABLED", True)
    await main.start_optional_demo_lot()
    await asyncio.wait_for(started.wait(), 1)
    await main.stop_optional_demo_lot()
    assert main._demo_lot_task is None


async def test_worker_survives_a_failing_round(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    calls = 0
    done = asyncio.Event()

    async def flaky(*_args) -> None:  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("database is waking up")
        done.set()

    monkeypatch.setattr(demo_lot, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(demo_lot, "_sync_once", flaky)
    task = asyncio.create_task(demo_lot.demo_lot_worker(None))  # type: ignore[arg-type]
    await asyncio.wait_for(done.wait(), 1)
    task.cancel()
    assert calls >= 2


@pytest.mark.parametrize(("free", "total"), [(600, 500), (-1, 500), (0, 0), (1, -1)])
def test_impossible_counts_are_refused(free: int, total: int) -> None:
    with pytest.raises(ValueError, match="free <= total"):
        Counts(free, total, NOW, "fixed")


def test_impossible_fixed_counts_stop_the_service_at_import() -> None:
    source = Path(str(demo_lot.__file__)).read_text(encoding="utf-8")
    line = "FIXED_COUNTS: tuple[int, int] | None = None"
    assert source.count(line) == 1
    edited = compile(source.replace(line, "FIXED_COUNTS = (600, 500)"), demo_lot.__file__, "exec")
    module = ModuleType("edited_demo_lot")
    module.__file__ = demo_lot.__file__
    sys.modules[module.__name__] = module  # dataclasses look their module up
    try:
        with pytest.raises(ValueError, match="free <= total"):
            exec(edited, module.__dict__)
    finally:
        del sys.modules[module.__name__]


@pytest.mark.parametrize("origin", ["live", "recorded", "fixed"])
async def test_search_says_where_the_counts_come_from(
    db_session: AsyncSession, authed_client: httpx.AsyncClient, origin: str
) -> None:
    await seed_demo_lot(db_session)
    await store_counts(db_session, Counts(312, 500, datetime.now(UTC), origin))  # type: ignore[arg-type]
    await add_lot(db_session, "real", DEMO_LOT.lat, DEMO_LOT.lon)
    await add_snapshot(db_session, "real", minutes_ago=1)
    await db_session.commit()
    r = await authed_client.post(
        "/v1/lots/search/v2",
        json={"destination": {"lat": DEMO_LOT.lat, "lon": DEMO_LOT.lon}, "routing_enabled": False},
    )
    found = {lot["lot_id"]: lot for lot in r.json()["recommendations"]}
    assert found[DEMO_LOT.id]["counts_source"] == origin
    assert found[DEMO_LOT.id]["free_spots"] == 312
    assert found["real"]["counts_source"] is None
