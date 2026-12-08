"""Build coarse parking forecasts from unique real provider observations."""

import math
from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from services.shared.models import LotStat, LotStatus, OccupancySnapshot

LOCAL_TZ = ZoneInfo("Asia/Jerusalem")
HISTORY_WINDOW = timedelta(days=90)
RECENCY_HALF_LIFE = timedelta(days=14)
MIN_SAMPLES = 3
OCCUPANCY_VALUE = {
    LotStatus.AVAILABLE: 0.25,
    LotStatus.LIMITED: 0.75,
    LotStatus.FULL: 1.0,
}


async def prune_old_snapshots(session: AsyncSession, now: datetime) -> int:
    """Delete snapshots older than the history window. Returns rows removed."""
    result = await session.execute(
        delete(OccupancySnapshot).where(
            OccupancySnapshot.observed_at < now - HISTORY_WINDOW,
        )
    )
    return int(result.rowcount) if result.rowcount else 0  # type: ignore[attr-defined]


async def has_new_data(session: AsyncSession, lot_ids: list[str], since: datetime) -> bool:
    """Return True if any live snapshot exists for these lots after *since*."""
    row = await session.execute(
        select(func.count())
        .select_from(OccupancySnapshot)
        .where(
            OccupancySnapshot.lot_id.in_(lot_ids),
            OccupancySnapshot.source == "live",
            OccupancySnapshot.observed_at > since,
        )
        .limit(1)
    )
    return (row.scalar() or 0) > 0


async def refresh_real_stats(
    session: AsyncSession,
    lot_ids: list[str],
    now: datetime,
    *,
    since: datetime | None = None,
) -> int:
    """Replace affected forecast bins using distinct live source observations.

    When *since* is given, skip retraining if no new snapshots exist after that
    timestamp (avoids reloading 90 days of data on every cycle).  Returns -1
    when skipped.
    """
    if not lot_ids:
        return 0
    if since is not None and not await has_new_data(session, lot_ids, since):
        return -1
    # GIS polls can repeat the same provider observation many times. Deduplicate
    # in PostgreSQL, so the application does not hydrate every repeated snapshot.
    # Prefer the most recently fetched copy if the provider corrected its status.
    latest = (
        select(
            OccupancySnapshot.lot_id,
            OccupancySnapshot.observed_at,
            OccupancySnapshot.fetched_at,
            OccupancySnapshot.status,
        )
        .where(
            OccupancySnapshot.lot_id.in_(lot_ids),
            OccupancySnapshot.source == "live",
            OccupancySnapshot.observed_at >= now - HISTORY_WINDOW,
            OccupancySnapshot.observed_at <= now,
            OccupancySnapshot.fetched_at >= OccupancySnapshot.observed_at,
            OccupancySnapshot.fetched_at <= now,
        )
        .ext(distinct_on(OccupancySnapshot.lot_id, OccupancySnapshot.observed_at))
        .order_by(
            OccupancySnapshot.lot_id,
            OccupancySnapshot.observed_at,
            OccupancySnapshot.fetched_at.desc(),
            OccupancySnapshot.id.desc(),
        )
        .subquery()
    )
    competing = aliased(OccupancySnapshot)
    unresolved = (
        select(competing.id)
        .where(
            competing.lot_id == latest.c.lot_id,
            competing.observed_at == latest.c.observed_at,
            competing.fetched_at == latest.c.fetched_at,
            competing.source == "live",
            competing.status != latest.c.status,
        )
        .exists()
    )
    rows = (
        await session.execute(
            select(latest.c.lot_id, latest.c.observed_at, latest.c.status).where(
                latest.c.status.in_(tuple(OCCUPANCY_VALUE)), ~unresolved
            )
        )
    ).all()

    bins: dict[tuple[str, int, int], list[tuple[float, float]]] = defaultdict(list)
    half_life_secs = RECENCY_HALF_LIFE.total_seconds()
    for lot_id, observed_at, status in rows:
        local = observed_at.astimezone(LOCAL_TZ)
        age_secs = (now - observed_at).total_seconds()
        weight = math.exp(-math.log(2) * age_secs / half_life_secs)
        bins[(lot_id, local.weekday(), local.hour)].append((OCCUPANCY_VALUE[status], weight))

    await session.execute(delete(LotStat).where(LotStat.lot_id.in_(lot_ids)))
    stats = [
        LotStat(
            lot_id=lot_id,
            day_of_week=day,
            hour=hour,
            avg_occupancy=sum(value * weight for value, weight in pairs)
            / sum(weight for _, weight in pairs),
            sample_count=len(pairs),
        )
        for (lot_id, day, hour), pairs in bins.items()
        if len(pairs) >= MIN_SAMPLES
    ]
    session.add_all(stats)
    return len(stats)
