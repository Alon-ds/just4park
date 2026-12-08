from datetime import UTC, datetime, timedelta
from math import exp, log

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.forecast_training import (
    prune_old_snapshots,
    refresh_real_stats,
)
from services.shared.models import LotStat, LotStatus, OccupancySnapshot
from tests.public_lots_service.conftest import CENTER, add_lot


async def test_training_requires_three_unique_real_observations(db_session: AsyncSession) -> None:
    lot = await add_lot(db_session, "history", *CENTER)
    now = datetime(2026, 11, 30, 10, tzinfo=UTC)
    for observed, status in [
        (now - timedelta(days=7), LotStatus.AVAILABLE),
        (now - timedelta(days=14), LotStatus.LIMITED),
        (now - timedelta(days=21), LotStatus.FULL),
    ]:
        for fetched_offset in (0, 2):
            db_session.add(
                OccupancySnapshot(
                    lot_id=lot.id,
                    observed_at=observed,
                    fetched_at=observed + timedelta(minutes=fetched_offset),
                    status=status,
                    confidence=1,
                    source="live",
                )
            )
    db_session.add(
        OccupancySnapshot(
            lot_id=lot.id,
            observed_at=now - timedelta(days=28),
            fetched_at=now - timedelta(days=28),
            status=LotStatus.FULL,
            confidence=1,
            source="sample",
        )
    )
    await db_session.flush()

    assert await refresh_real_stats(db_session, [lot.id], now) == 1
    stat = (await db_session.scalars(select(LotStat))).one()
    assert stat.sample_count == 3
    weights = [exp(-log(2) * days / 14) for days in (7, 14, 21)]
    expected = sum(
        value * weight for value, weight in zip((0.25, 0.75, 1.0), weights, strict=False)
    ) / sum(weights)
    assert stat.avg_occupancy == pytest.approx(expected)


async def test_training_weights_recent_data_and_excludes_future_observations(
    db_session: AsyncSession,
) -> None:
    lot = await add_lot(db_session, "recency-weighted", *CENTER)
    now = datetime(2026, 11, 30, 10, tzinfo=UTC)
    for days_ago, status in (
        (7, LotStatus.AVAILABLE),
        (14, LotStatus.AVAILABLE),
        (21, LotStatus.FULL),
        (-7, LotStatus.FULL),
    ):
        observed_at = now - timedelta(days=days_ago)
        db_session.add(
            OccupancySnapshot(
                lot_id=lot.id,
                observed_at=observed_at,
                fetched_at=now,
                status=status,
                confidence=1.0,
                source="live",
            )
        )
    await db_session.flush()

    assert await refresh_real_stats(db_session, [lot.id], now) == 1
    stat = (await db_session.scalars(select(LotStat))).one()
    assert stat.sample_count == 3
    assert stat.avg_occupancy < 0.5


async def test_training_does_not_publish_thin_history(db_session: AsyncSession) -> None:
    lot = await add_lot(db_session, "thin", *CENTER)
    now = datetime(2026, 11, 30, 10, tzinfo=UTC)
    db_session.add(
        OccupancySnapshot(
            lot_id=lot.id,
            observed_at=now,
            fetched_at=now,
            status=LotStatus.AVAILABLE,
            confidence=1,
            source="live",
        )
    )
    await db_session.flush()
    assert await refresh_real_stats(db_session, [lot.id], now) == 0
    assert list(await db_session.scalars(select(LotStat))) == []


@pytest.mark.filterwarnings("error::sqlalchemy.exc.SADeprecationWarning")
async def test_training_uses_latest_fetch_for_repeated_provider_observation(
    db_session: AsyncSession,
) -> None:
    lot = await add_lot(db_session, "corrected-status", *CENTER)
    now = datetime(2026, 11, 30, 10, tzinfo=UTC)
    for days_ago in (7, 14, 21):
        observed_at = now - timedelta(days=days_ago)
        # A provider correction for the same observed_at must count only once.
        for minutes_later, status in (
            (0, LotStatus.FULL),
            (2, LotStatus.AVAILABLE),
        ):
            db_session.add(
                OccupancySnapshot(
                    lot_id=lot.id,
                    observed_at=observed_at,
                    fetched_at=observed_at + timedelta(minutes=minutes_later),
                    status=status,
                    confidence=1,
                    source="live",
                )
            )
    await db_session.flush()

    assert await refresh_real_stats(db_session, [lot.id], now) == 1
    stat = (await db_session.scalars(select(LotStat))).one()
    assert stat.sample_count == 3
    assert stat.avg_occupancy == 0.25


async def test_training_does_not_use_provider_correction_fetched_after_cutoff(
    db_session: AsyncSession,
) -> None:
    lot = await add_lot(db_session, "late-correction", *CENTER)
    now = datetime(2026, 11, 30, 10, tzinfo=UTC)
    for days_ago in (7, 14, 21):
        observed_at = now - timedelta(days=days_ago)
        db_session.add(
            OccupancySnapshot(
                lot_id=lot.id,
                observed_at=observed_at,
                fetched_at=observed_at,
                status=LotStatus.FULL,
                confidence=1,
                source="live",
            )
        )
    correction_observed_at = now - timedelta(days=7)
    db_session.add(
        OccupancySnapshot(
            lot_id=lot.id,
            observed_at=correction_observed_at,
            fetched_at=now + timedelta(seconds=1),
            status=LotStatus.AVAILABLE,
            confidence=1,
            source="live",
        )
    )
    await db_session.flush()

    assert await refresh_real_stats(db_session, [lot.id], now) == 1
    stat = (await db_session.scalars(select(LotStat))).one()
    assert stat.sample_count == 3
    assert stat.avg_occupancy == pytest.approx(1.0)


@pytest.mark.parametrize("correction", [LotStatus.UNKNOWN, LotStatus.CLOSED])
async def test_latest_unavailable_correction_does_not_resurrect_older_status(
    db_session: AsyncSession, correction: LotStatus
) -> None:
    lot = await add_lot(db_session, f"corrected-{correction.value}", *CENTER)
    now = datetime(2026, 11, 30, 10, tzinfo=UTC)
    for days_ago in (7, 14, 21):
        at = now - timedelta(days=days_ago)
        db_session.add(
            OccupancySnapshot(
                lot_id=lot.id,
                observed_at=at,
                fetched_at=at,
                status=LotStatus.AVAILABLE,
                confidence=1,
                source="live",
            )
        )
    corrected_at = now - timedelta(days=7)
    db_session.add(
        OccupancySnapshot(
            lot_id=lot.id,
            observed_at=corrected_at,
            fetched_at=corrected_at + timedelta(minutes=2),
            status=correction,
            confidence=1,
            source="live",
        )
    )
    await db_session.flush()

    assert await refresh_real_stats(db_session, [lot.id], now) == 0
    assert list(await db_session.scalars(select(LotStat))) == []


async def test_equal_fetch_conflict_is_not_training_evidence(db_session: AsyncSession) -> None:
    lot = await add_lot(db_session, "equal-fetch-conflict", *CENTER)
    now = datetime(2026, 11, 30, 10, tzinfo=UTC)
    for days_ago in (7, 14, 21):
        at = now - timedelta(days=days_ago)
        db_session.add(
            OccupancySnapshot(
                lot_id=lot.id,
                observed_at=at,
                fetched_at=at,
                status=LotStatus.FULL,
                confidence=1,
                source="live",
            )
        )
    at = now - timedelta(days=7)
    db_session.add(
        OccupancySnapshot(
            lot_id=lot.id,
            observed_at=at,
            fetched_at=at,
            status=LotStatus.AVAILABLE,
            confidence=1,
            source="live",
        )
    )
    await db_session.flush()

    assert await refresh_real_stats(db_session, [lot.id], now) == 0


async def test_training_does_not_mix_observations_from_different_lots(
    db_session: AsyncSession,
) -> None:
    first = await add_lot(db_session, "first-forecast", *CENTER)
    second = await add_lot(db_session, "second-forecast", *CENTER)
    now = datetime(2026, 11, 30, 10, tzinfo=UTC)
    for days_ago in (7, 14, 21):
        at = now - timedelta(days=days_ago)
        for lot_id, status in (
            (first.id, LotStatus.AVAILABLE),
            (second.id, LotStatus.FULL),
        ):
            db_session.add(
                OccupancySnapshot(
                    lot_id=lot_id,
                    observed_at=at,
                    fetched_at=at,
                    status=status,
                    confidence=1,
                    source="live",
                )
            )
    await db_session.flush()

    assert await refresh_real_stats(db_session, [first.id, second.id], now) == 2
    stats = (await db_session.scalars(select(LotStat))).all()
    assert {row.lot_id: (row.sample_count, row.avg_occupancy) for row in stats} == {
        first.id: (3, 0.25),
        second.id: (3, 1.0),
    }


async def test_prune_removes_only_snapshots_older_than_90_days(db_session: AsyncSession) -> None:
    lot = await add_lot(db_session, "retention", *CENTER)
    now = datetime(2026, 11, 30, 10, tzinfo=UTC)
    boundary = now - timedelta(days=90)
    for observed_at, source in [
        (boundary - timedelta(seconds=1), "live"),
        (boundary - timedelta(days=1), "sample"),
        (boundary, "live"),
        (now, "live"),
    ]:
        db_session.add(
            OccupancySnapshot(
                lot_id=lot.id,
                observed_at=observed_at,
                fetched_at=now,
                status=LotStatus.AVAILABLE,
                confidence=1.0,
                source=source,
            )
        )
    await db_session.flush()

    assert await prune_old_snapshots(db_session, now) == 2
    remaining = list(await db_session.scalars(select(OccupancySnapshot)))
    assert sorted(snapshot.observed_at for snapshot in remaining) == [boundary, now]
    assert await prune_old_snapshots(db_session, now) == 0
