from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.occupancy_provider import get_occupancy
from services.shared.config import settings
from services.shared.models import LotStat, LotStatus
from tests.public_lots_service.conftest import add_lot, add_snapshot


@pytest.fixture(autouse=True)
def enable_forecast_for_historical_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "PUBLIC_LOT_FORECASTS_ENABLED", True)


async def test_unapproved_forecast_abstains_without_substituting_a_live_reading(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "PUBLIC_LOT_FORECASTS_ENABLED", False)
    now = datetime(2030, 1, 7, 7, 15, tzinfo=UTC)
    await add_lot(db_session, "lot1", 32.08, 34.78)
    db_session.add(
        LotStat(lot_id="lot1", day_of_week=0, hour=10, avg_occupancy=0.1, sample_count=40)
    )
    await db_session.flush()

    reading = await get_occupancy(db_session, "lot1", now + timedelta(hours=1), now=now)
    assert reading.status == LotStatus.UNKNOWN
    assert reading.source == "none"
    assert reading.confidence == 0


@pytest.mark.filterwarnings("error::sqlalchemy.exc.SADeprecationWarning")
async def test_live_reading_used_when_fresh(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    await add_snapshot(db_session, "lot1", minutes_ago=5, status=LotStatus.LIMITED)
    reading = await get_occupancy(db_session, "lot1", datetime.now(UTC))
    assert reading.source == "live"
    assert reading.is_stale is False
    assert reading.status == LotStatus.LIMITED
    assert reading.confidence == 1.0
    assert 4.9 < (reading.freshness_minutes or 0) < 5.5


async def test_s3_live_reading_replaces_database_history_when_enabled(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.public_lots_service.services import s3_occupancy_reader

    monkeypatch.setattr(settings, "GIS_S3_LATEST_ENABLED", True)
    await add_lot(db_session, "tlv_1", 32.08, 34.78)
    await add_snapshot(db_session, "tlv_1", minutes_ago=1, status=LotStatus.FULL)
    now = datetime.now(UTC)
    fetched = now - timedelta(minutes=2)
    observed = now - timedelta(minutes=3)

    async def fake_read(lot_ids, now):
        return (
            {
                "tlv_1": s3_occupancy_reader.S3OccupancyState(
                    status=LotStatus.AVAILABLE,
                    observed_at=observed,
                    fetched_at=fetched,
                )
            }
            if "tlv_1" in lot_ids
            else {}
        )

    monkeypatch.setattr(s3_occupancy_reader, "get_latest_occupancies", fake_read)

    reading = await get_occupancy(db_session, "tlv_1", now, now=now)
    assert reading.status == LotStatus.AVAILABLE
    assert reading.source == "live"
    assert reading.observed_at == observed
    assert reading.fetched_at == fetched


async def test_stale_reading_flagged(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    await add_snapshot(db_session, "lot1", minutes_ago=11)
    reading = await get_occupancy(db_session, "lot1", datetime.now(UTC))
    assert reading.source == "none"
    assert reading.is_stale is True
    assert reading.status == LotStatus.UNKNOWN
    assert reading.confidence == 0


async def test_staleness_boundary_is_ten_minutes(db_session: AsyncSession):
    await add_lot(db_session, "fresh", 32.08, 34.78)
    await add_lot(db_session, "old", 32.08, 34.78)
    await add_snapshot(db_session, "fresh", minutes_ago=9.5)
    await add_snapshot(db_session, "old", minutes_ago=10.5)
    now = datetime.now(UTC)
    assert (await get_occupancy(db_session, "fresh", now)).is_stale is False
    assert (await get_occupancy(db_session, "old", now)).is_stale is True


async def test_forecast_used_when_no_live(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    at = datetime(2026, 11, 30, 7, 15, tzinfo=UTC)  # Monday 09:15 in Asia/Jerusalem (UTC+2)
    db_session.add(
        LotStat(lot_id="lot1", day_of_week=0, hour=9, avg_occupancy=0.95, sample_count=40)
    )
    db_session.add(
        LotStat(lot_id="lot1", day_of_week=0, hour=10, avg_occupancy=0.1, sample_count=40)
    )
    await db_session.flush()
    reading = await get_occupancy(db_session, "lot1", at)
    assert reading.source == "forecast"
    assert reading.status == LotStatus.FULL
    assert 0 < reading.confidence < 1.0
    assert reading.is_stale is False


async def test_unknown_when_nothing(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    reading = await get_occupancy(db_session, "lot1", datetime.now(UTC))
    assert reading.status == LotStatus.UNKNOWN
    assert reading.confidence == 0.0
    assert reading.source == "none"
    assert reading.is_stale is False


async def test_forecast_keyed_by_local_time_across_dst(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    db_session.add(
        LotStat(lot_id="lot1", day_of_week=0, hour=9, avg_occupancy=0.95, sample_count=40)
    )
    db_session.add(
        LotStat(lot_id="lot1", day_of_week=0, hour=10, avg_occupancy=0.1, sample_count=40)
    )
    await db_session.flush()
    # Summer (UTC+3): 07:15 UTC is 10:15 local -> the hour-10 row.
    summer = await get_occupancy(db_session, "lot1", datetime(2026, 6, 15, 7, 15, tzinfo=UTC))
    assert summer.status == LotStatus.AVAILABLE
    # Late Sunday UTC is already Monday in Tel Aviv: Sun 22:30 UTC (winter) = Mon 00:30 local.
    db_session.add(
        LotStat(lot_id="lot1", day_of_week=0, hour=0, avg_occupancy=0.95, sample_count=40)
    )
    await db_session.flush()
    late = await get_occupancy(db_session, "lot1", datetime(2026, 11, 29, 22, 30, tzinfo=UTC))
    assert late.status == LotStatus.FULL


async def _stat(session: AsyncSession, lot_id: str, avg: float, at: datetime) -> None:
    from zoneinfo import ZoneInfo

    local = at.astimezone(ZoneInfo("Asia/Jerusalem"))
    session.add(
        LotStat(
            lot_id=lot_id,
            day_of_week=local.weekday(),
            hour=local.hour,
            avg_occupancy=avg,
            sample_count=40,
        )
    )
    await session.flush()


async def test_unknown_snapshot_falls_through_to_forecast(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    await add_snapshot(db_session, "lot1", minutes_ago=1, status=LotStatus.UNKNOWN, confidence=0.0)
    now = datetime.now(UTC)
    await _stat(db_session, "lot1", 0.95, now)
    reading = await get_occupancy(db_session, "lot1", now, now=now)
    assert reading.source == "forecast"
    assert reading.status == LotStatus.FULL


async def test_unknown_snapshot_without_forecast_is_none(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    await add_snapshot(db_session, "lot1", minutes_ago=1, status=LotStatus.UNKNOWN)
    reading = await get_occupancy(db_session, "lot1", datetime.now(UTC))
    assert reading.source == "none"
    assert reading.status == LotStatus.UNKNOWN


async def test_snapshot_older_than_an_hour_is_treated_as_missing(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    await add_snapshot(db_session, "lot1", minutes_ago=120, status=LotStatus.AVAILABLE)
    now = datetime.now(UTC)
    await _stat(db_session, "lot1", 0.7, now)
    reading = await get_occupancy(db_session, "lot1", now, now=now)
    assert reading.source == "forecast"
    assert reading.status == LotStatus.LIMITED
    assert reading.freshness_minutes is None


async def test_snapshot_between_ten_and_sixty_minutes_stays_live_but_stale(
    db_session: AsyncSession,
):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    await add_snapshot(db_session, "lot1", minutes_ago=45, status=LotStatus.AVAILABLE)
    now = datetime.now(UTC)
    await _stat(db_session, "lot1", 0.95, now)
    reading = await get_occupancy(db_session, "lot1", now, now=now)
    assert (reading.source, reading.is_stale) == ("none", True)
    assert reading.status == LotStatus.UNKNOWN
    assert reading.confidence == 0


async def test_sample_snapshot_is_labelled_sample(db_session: AsyncSession):
    from sqlalchemy import update

    from services.shared.models import OccupancySnapshot

    await add_lot(db_session, "lot1", 32.08, 34.78)
    await add_snapshot(db_session, "lot1", minutes_ago=1)
    await db_session.execute(update(OccupancySnapshot).values(source="sample"))
    reading = await get_occupancy(db_session, "lot1", datetime.now(UTC))
    assert reading.source == "sample"


async def test_future_at_uses_forecast_instead_of_live(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    await add_snapshot(db_session, "lot1", minutes_ago=1, status=LotStatus.AVAILABLE)
    now = datetime.now(UTC)
    later = now + timedelta(hours=2)
    await _stat(db_session, "lot1", 0.95, later)
    assert (await get_occupancy(db_session, "lot1", later, now=now)).source == "forecast"
    # within 30 minutes the live reading still wins
    soon = now + timedelta(minutes=29)
    assert (await get_occupancy(db_session, "lot1", soon, now=now)).source == "live"


async def test_future_at_without_forecast_is_none_not_live(db_session: AsyncSession):
    await add_lot(db_session, "lot1", 32.08, 34.78)
    await add_snapshot(db_session, "lot1", minutes_ago=1, status=LotStatus.AVAILABLE)
    now = datetime.now(UTC)
    reading = await get_occupancy(db_session, "lot1", now + timedelta(hours=3), now=now)
    assert reading.source == "none"
