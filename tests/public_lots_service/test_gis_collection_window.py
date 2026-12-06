import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from services.public_lots_service.services.gis_client import GISLotRaw
from services.public_lots_service.services.ingestion import _collection_window_start, ingest_lots
from services.shared.models import LotStatus, OccupancySnapshot
from tests.conftest import TEST_DATABASE_URL
from tests.public_lots_service.conftest import CENTER

FIRST = datetime(2026, 12, 6, 15, 22, 23, tzinfo=UTC)
LOCAL = ZoneInfo("Asia/Jerusalem")
EPOCH_MS = int(FIRST.astimezone(LOCAL).replace(tzinfo=UTC).timestamp() * 1000)


def test_collection_window_uses_utc_fetched_at() -> None:
    assert _collection_window_start(FIRST) == datetime(2026, 12, 6, 15, 20, tzinfo=UTC)
    assert _collection_window_start(FIRST + timedelta(minutes=8)) == datetime(
        2026, 12, 6, 15, 30, tzinfo=UTC
    )


async def test_retry_and_later_unknown_keep_one_live_row(db_session) -> None:
    raw = GISLotRaw("window", "Window lot", *CENTER, LotStatus.AVAILABLE, observed_at=EPOCH_MS)
    first = await ingest_lots(db_session, [raw], now=FIRST)
    retry = await ingest_lots(db_session, [raw], now=FIRST)
    assert first["snapshots_created"] == 1
    assert retry["snapshots_created"] == 0

    raw.observed_at = None
    later = FIRST + timedelta(minutes=1)
    update = await ingest_lots(db_session, [raw], now=later)
    assert update["snapshots_created"] == 0
    rows = (await db_session.scalars(select(OccupancySnapshot))).all()
    assert len(rows) == 1
    assert rows[0].status == LotStatus.UNKNOWN
    assert rows[0].observed_at == rows[0].fetched_at == later
    assert rows[0].collection_window_start == datetime(2026, 12, 6, 15, 20, tzinfo=UTC)

    raw.status = LotStatus.CLOSED
    raw.observed_at = EPOCH_MS
    next_window = await ingest_lots(db_session, [raw], now=FIRST + timedelta(minutes=8))
    assert next_window["snapshots_created"] == 1
    assert await db_session.scalar(select(func.count()).select_from(OccupancySnapshot)) == 2
    latest = (
        await db_session.scalars(select(OccupancySnapshot).order_by(OccupancySnapshot.id.desc()))
    ).first()
    assert latest is not None and latest.status == LotStatus.CLOSED
    assert latest.observed_at == FIRST


async def test_concurrent_live_ingest_has_one_row(db_session) -> None:
    engine = create_async_engine(TEST_DATABASE_URL)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    raw = GISLotRaw("concurrent", "Concurrent lot", *CENTER, LotStatus.LIMITED)
    try:
        async with factory() as first_session, factory() as second_session:
            results = await asyncio.gather(
                ingest_lots(first_session, [raw], now=FIRST),
                ingest_lots(second_session, [raw], now=FIRST + timedelta(seconds=2)),
            )
        assert sum(result["snapshots_created"] for result in results) == 1
        rows = (
            await db_session.scalars(
                select(OccupancySnapshot).where(OccupancySnapshot.lot_id == "tlv_concurrent")
            )
        ).all()
        assert len(rows) == 1
        assert rows[0].fetched_at == FIRST + timedelta(seconds=2)
        assert rows[0].collection_window_start == datetime(2026, 12, 6, 15, 20, tzinfo=UTC)
    finally:
        await engine.dispose()
