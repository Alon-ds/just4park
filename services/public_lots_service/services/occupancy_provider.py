import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.demo_lot import (
    COUNTS_ORIGINS,
    DEMO_LOT,
    CountsOrigin,
)
from services.shared.config import settings
from services.shared.models import LotStat, LotStatus, OccupancySnapshot

# LotStat rows are keyed by Asia/Jerusalem local weekday (Mon=0) and hour.
LOCAL_TZ = ZoneInfo("Asia/Jerusalem")
STALE_AFTER = timedelta(minutes=10)  # older live readings are flagged is_stale
SNAPSHOT_MAX_AGE = timedelta(minutes=60)  # older snapshots are ignored (-> forecast)
FORECAST_AFTER = timedelta(minutes=30)  # a start time further out than this is forecast-only
FORECAST_BASE_CONFIDENCE = 0.4
FORECAST_MAX_CONFIDENCE = 0.75
FORECAST_CONFIDENCE_SCALE = 20
FULL_THRESHOLD = 0.9
LIMITED_THRESHOLD = 0.6
SYNC_RACE = timedelta(seconds=10)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OccupancyReading:
    """How full a lot is: its status and confidence, where the reading comes from (live, forecast,
    sample or none), whether it is stale and how fresh it is, the exact free spots when a gate
    camera provides them, and the observation and fetch times.
    """

    status: LotStatus
    confidence: float
    # "sample" = bundled demo data (scripts/seed/seed_lots.py fallback), never a real reading.
    source: Literal["live", "sample", "forecast", "none"]
    is_stale: bool
    freshness_minutes: float | None = None
    free_spots: int | None = None  # exact count, only from a gate camera
    observed_at: datetime | None = None
    fetched_at: datetime | None = None
    # Demo lot only: the reading above is as fresh as a live one also for a recorded loop.
    counts_origin: CountsOrigin | None = None


def _forecast_status(avg_occupancy: float) -> LotStatus:
    """Turn an average occupancy (0 to 1) into a status: FULL at 0.9 or more, LIMITED at 0.6 or more,
    otherwise AVAILABLE.
    """
    if avg_occupancy >= FULL_THRESHOLD:
        return LotStatus.FULL
    if avg_occupancy >= LIMITED_THRESHOLD:
        return LotStatus.LIMITED
    return LotStatus.AVAILABLE


def _snapshot_reading(snapshot: OccupancySnapshot, now: datetime) -> OccupancyReading | None:
    """Turn the latest saved snapshot of a lot into an OccupancyReading, or None if it cannot be used
    now.

    An UNKNOWN snapshot, or one older than 60 minutes, gives None (the caller then falls back to a
    forecast). A snapshot older than 10 minutes gives a "stale" reading with status UNKNOWN and
    confidence 0. Otherwise the reading keeps the snapshot's status and confidence and is marked
    live (or sample).
    """
    if snapshot.status == LotStatus.UNKNOWN:
        return None
    observed_at = snapshot.observed_at
    counts_origin = COUNTS_ORIGINS.get(snapshot.source)
    if counts_origin and observed_at - now < SYNC_RACE:
        # Rewritten every few seconds, so a sync can land just after this request took "now".
        observed_at = min(observed_at, now)
    age = now - observed_at
    if not timedelta(0) <= age <= SNAPSHOT_MAX_AGE:
        return None
    if age > STALE_AFTER:
        return OccupancyReading(
            status=LotStatus.UNKNOWN,
            confidence=0.0,
            source="none",
            is_stale=True,
            freshness_minutes=age.total_seconds() / 60,
            observed_at=observed_at,
            fetched_at=snapshot.fetched_at,
        )
    return OccupancyReading(
        status=snapshot.status,
        confidence=snapshot.confidence,
        source="sample" if snapshot.source == "sample" else "live",
        is_stale=False,
        freshness_minutes=age.total_seconds() / 60,
        free_spots=snapshot.free_spots,
        observed_at=observed_at,
        fetched_at=snapshot.fetched_at,
        counts_origin=counts_origin,
    )


def _forecast_confidence(sample_count: int) -> float:
    """Give a confidence between 0.4 and 0.75 that grows with the amount of history behind a forecast
    (it reaches the top at 20 samples; 0 samples gives 0).

    This only says how much data there is. It is not the probability that the lot is available.
    """
    if sample_count <= 0:
        return 0.0
    ratio = min(sample_count / FORECAST_CONFIDENCE_SCALE, 1.0)
    return FORECAST_BASE_CONFIDENCE + ratio * (FORECAST_MAX_CONFIDENCE - FORECAST_BASE_CONFIDENCE)


def _forecast_reading(stat: LotStat) -> OccupancyReading:
    """Build a forecast reading from a lot's historical statistics: the status from the average
    occupancy, the confidence from the sample count, source "forecast".
    """
    return OccupancyReading(
        status=_forecast_status(stat.avg_occupancy),
        confidence=_forecast_confidence(stat.sample_count),
        source="forecast",
        is_stale=False,
    )


async def get_occupancies(
    session: AsyncSession,
    lot_ids: list[str],
    at: datetime,
    now: datetime | None = None,
) -> dict[str, OccupancyReading]:
    """Find the occupancy of many lots at once, with at most two database queries.

    For a start time up to 30 minutes ahead, it uses the latest snapshot of each lot (see
    `_snapshot_reading`). For lots without a usable snapshot, or for a start time further away, it
    uses a forecast from the lot's past statistics for the same local weekday and hour. A lot with
    nothing gets status UNKNOWN. Returns a dictionary from lot id to reading.
    """
    if not lot_ids:
        return {}
    now = now or datetime.now(UTC)
    at = at if at.tzinfo else at.replace(tzinfo=UTC)
    unknown = OccupancyReading(
        status=LotStatus.UNKNOWN, confidence=0.0, source="none", is_stale=False
    )
    readings: dict[str, OccupancyReading] = {}

    if at - now <= FORECAST_AFTER:
        snapshot_ids = lot_ids
        if settings.GIS_S3_LATEST_ENABLED:
            from services.public_lots_service.services.s3_occupancy_reader import (
                get_latest_occupancies,
            )

            try:
                states = await get_latest_occupancies(lot_ids, now=now)
            except Exception as exc:
                logger.warning("latest GIS S3 occupancy unavailable (%s)", type(exc).__name__)
                states = {}
            for lot_id, state in states.items():
                fetched_age = now - state.fetched_at
                if not timedelta(0) <= fetched_age <= SNAPSHOT_MAX_AGE:
                    continue
                observed_age = now - state.observed_at if state.observed_at else fetched_age
                if state.status != LotStatus.UNKNOWN and not (
                    timedelta(0) <= observed_age <= SNAPSHOT_MAX_AGE
                ):
                    continue
                stale = observed_age > STALE_AFTER
                readings[lot_id] = OccupancyReading(
                    status=LotStatus.UNKNOWN if stale else state.status,
                    confidence=0.0 if stale or state.status == LotStatus.UNKNOWN else 1.0,
                    source="none" if stale else "live",
                    is_stale=stale,
                    freshness_minutes=max(0.0, observed_age.total_seconds() / 60),
                    observed_at=state.observed_at,
                    fetched_at=state.fetched_at,
                )
            # The municipal feed never carries the demo lot; its counts are only in PostgreSQL.
            snapshot_ids = [i for i in lot_ids if i == DEMO_LOT.id]
        if snapshot_ids:
            snapshots = (
                await session.scalars(
                    select(OccupancySnapshot)
                    .where(OccupancySnapshot.lot_id.in_(snapshot_ids))
                    .ext(distinct_on(OccupancySnapshot.lot_id))
                    .order_by(
                        OccupancySnapshot.lot_id,
                        OccupancySnapshot.fetched_at.desc(),
                        OccupancySnapshot.id.desc(),
                    )
                )
            ).all()
            for snapshot in snapshots:
                reading = _snapshot_reading(snapshot, now)
                if reading is not None:
                    readings[snapshot.lot_id] = reading

    missing = [lot_id for lot_id in lot_ids if lot_id not in readings]
    if missing and settings.PUBLIC_LOT_FORECASTS_ENABLED:
        local = at.astimezone(LOCAL_TZ)
        stats = (
            await session.scalars(
                select(LotStat)
                .where(
                    LotStat.lot_id.in_(missing),
                    LotStat.day_of_week == local.weekday(),
                    LotStat.hour == local.hour,
                )
                .order_by(LotStat.id)
            )
        ).all()
        for stat in stats:
            readings.setdefault(stat.lot_id, _forecast_reading(stat))

    return {lot_id: readings.get(lot_id, unknown) for lot_id in lot_ids}


async def get_occupancy(
    session: AsyncSession, lot_id: str, at: datetime, now: datetime | None = None
) -> OccupancyReading:
    """Find the occupancy of one lot, using the same rules as `get_occupancies`."""
    return (await get_occupancies(session, [lot_id], at, now=now))[lot_id]
