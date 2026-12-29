"""The neighbourhood demo lot at Dizengoff 95: a real database record with simulated numbers.

THE ONE PLACE TO EDIT: ``DEMO_LOT`` and ``FIXED_COUNTS`` below hold every value the owner may
replace. A real camera replaces ``read_counts``; nothing else depends on where counts come from.

Everything here runs only when ``DEMO_LOT_ENABLED`` is true. With the flag off the record may
exist in the database but ``visible_lots`` / ``is_hidden`` keep it out of every response.
"""

import asyncio
import json
import logging
import time
from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, TypeVar

import httpx
from sqlalchemy import ColumnElement, select, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from services.public_lots_service.services.gate_counter import status_for
from services.public_lots_service.services.ranking_v2 import CandidateV2
from services.public_lots_service.services.tariff_repository import (
    DEMO_TARIFF_RULE,
    upsert_tariff,
)
from services.shared.config import settings
from services.shared.models import LotStatus, OccupancySnapshot, PublicLot
from services.shared.models.user import DEFAULT_CITY

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DemoLot:
    """The simulated demo lot: its id, name, address, position, capacity (shown until the first
    sync) and its demo tariff.
    """

    id: str
    name: str
    address: str
    lat: float
    lon: float
    capacity: int  # shown until the first sync; then the simulation's own total is used
    hourly_agorot: int
    daily_max_agorot: int


CountsOrigin = Literal["live", "recorded", "fixed"]


def _check_counts(free: int, total: int) -> None:
    """Raise an error unless the total is positive and the free count is between 0 and the total."""
    if not (total > 0 and 0 <= free <= total):
        raise ValueError("demo lot counts must satisfy 0 <= free <= total and total > 0")


@dataclass(frozen=True)
class Counts:
    """Free and total spots of the demo lot, when they were observed and where they come from (live
    or a recording).
    """

    free: int
    total: int
    observed_at: datetime
    origin: CountsOrigin

    def __post_init__(self) -> None:
        """Validate the counts."""
        _check_counts(self.free, self.total)

    @property
    def occupied(self) -> int:
        """Occupied spots: total minus free."""
        return self.total - self.free


DEMO_LOT = DemoLot(
    id="demo-dizengoff-95",
    name="חניון שכונתי (הדמיה)",
    address="דיזנגוף 95, תל אביב",
    # Amazon Location's position for "דיזנגוף 95": 157 m from Dizengoff Square.
    lat=32.07899,
    lon=34.77382,
    capacity=500,
    hourly_agorot=2400,
    daily_max_agorot=9000,
)
# (free, total) to stop following the simulation, for example (190, 500). None = simulation.
FIXED_COUNTS: tuple[int, int] | None = None
if FIXED_COUNTS is not None:
    _check_counts(*FIXED_COUNTS)

# occupancy_snapshots.source for each origin of the counts; never "live" or "cv".
SNAPSHOT_SOURCES: dict[CountsOrigin, str] = {
    "live": "simulation",
    "recorded": "simulation_recorded",
    "fixed": "simulation_fixed",
}
COUNTS_ORIGINS = {source: origin for origin, source in SNAPSHOT_SOURCES.items()}
TIMELINE_PATH = Path(__file__).with_name("demo_lot_timeline.json")
POLL_SECONDS = 5.0
HEARTBEAT_SECONDS = 30.0  # an unchanged count is still re-confirmed this often
TARIFF_SOURCE_NAME = "הדמיה - תעריף לדוגמה"
TARIFF_SOURCE_URL = "https://example.invalid/just4park-demo-tariff"  # reserved: no real source


T = TypeVar("T")


def top_with_demo(
    ranked: Sequence[T], limit: int, candidate: Callable[[T], CandidateV2]
) -> list[T]:
    """Top ``limit`` of a ranked list, and after it the demo lot when it did not get there.

    It never takes the place of a real lot. A full demo lot is not added: there is no point in
    sending the driver to it.
    """
    top = list(ranked[:limit])
    for item in ranked[limit:]:
        lot = candidate(item)
        if lot.lot_id == DEMO_LOT.id and not is_hidden(lot.lot_id) and lot.status != LotStatus.FULL:
            top.append(item)
    return top


def is_hidden(lot_id: str) -> bool:
    """True for the demo lot while the demo lot is turned off, so that it is hidden from results."""
    return lot_id == DEMO_LOT.id and not settings.DEMO_LOT_ENABLED


def visible_lots() -> ColumnElement[bool]:
    """Search filter that drops the demo record while the flag is off."""
    return true() if settings.DEMO_LOT_ENABLED else PublicLot.id != DEMO_LOT.id


async def seed_demo_lot(session: AsyncSession) -> None:
    """Create the record, or refresh its descriptive fields. Never touches synced counts."""
    described = {
        "name": DEMO_LOT.name,
        "address": DEMO_LOT.address,
        "lat": DEMO_LOT.lat,
        "lon": DEMO_LOT.lon,
        "city": DEFAULT_CITY,
        "tariff_notes": "תעריף הדגמה, לא תעריף אמיתי",
        "cv_enabled": True,  # exact counts; no gate operator, so gate events are refused
    }
    await session.execute(
        insert(PublicLot)
        .values(
            id=DEMO_LOT.id,
            source_id=DEMO_LOT.id,
            status=LotStatus.UNKNOWN,
            capacity=DEMO_LOT.capacity,
            **described,
        )
        .on_conflict_do_update(index_elements=["id"], set_=described)
    )
    await upsert_tariff(
        session,
        lot_id=DEMO_LOT.id,
        source_name=TARIFF_SOURCE_NAME,
        source_url=TARIFF_SOURCE_URL,
        effective_from=None,
        effective_until=None,
        verification_status="unverified",
        raw_source_text="תעריף הדגמה שנקבע לצורך ההדמיה בלבד",
        rules=[
            {
                "type": DEMO_TARIFF_RULE,
                "hourly_agorot": DEMO_LOT.hourly_agorot,
                "daily_max_agorot": DEMO_LOT.daily_max_agorot,
            }
        ],
    )
    await session.commit()


async def store_counts(session: AsyncSession, counts: Counts | None) -> None:
    """Record the current counts as the lot's evidence; ``None`` records "unknown". Commits.

    One snapshot row is rewritten in place: a poll every few seconds must not fill the
    occupancy history that forecasts and archives are built from.
    """
    lot = (
        await session.execute(
            select(PublicLot).where(PublicLot.id == DEMO_LOT.id).with_for_update()
        )
    ).scalar_one()
    now = datetime.now(UTC)
    if counts is not None:
        lot.capacity = counts.total
    lot.occupied_count = counts.occupied if counts else None
    lot.status = status_for(counts.occupied, counts.total) if counts else LotStatus.UNKNOWN
    snapshot = await session.scalar(
        select(OccupancySnapshot)
        .where(OccupancySnapshot.lot_id == DEMO_LOT.id)
        .order_by(OccupancySnapshot.id.desc())
        .limit(1)
    )
    if snapshot is None:
        snapshot = OccupancySnapshot(lot_id=DEMO_LOT.id)
        session.add(snapshot)
    snapshot.source = SNAPSHOT_SOURCES[counts.origin if counts else "live"]
    snapshot.observed_at = counts.observed_at if counts else now
    snapshot.fetched_at = now
    snapshot.status = lot.status
    snapshot.confidence = 1.0 if counts else 0.0
    snapshot.free_spots = counts.free if counts else None
    await session.commit()


def recorded_counts(now: datetime) -> Counts | None:
    """The recorded loop of the same simulation, positioned by the wall clock."""
    try:
        data = json.loads(TIMELINE_PATH.read_text(encoding="utf-8"))
        rows, total = data["timeline"], int(data["total"])
        position = now.timestamp() % (rows[-1][0] or 1)
        row = rows[max(0, bisect_right([r[0] for r in rows], position) - 1)]
        return Counts(free=int(row[1]), total=total, observed_at=now, origin="recorded")
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        logger.warning("demo lot timeline unavailable (%s)", type(exc).__name__)
        return None


async def _live_counts(client: httpx.AsyncClient) -> Counts | None:
    """Read the live free and total spot counts from the camera service. Returns None when no lot
    has a live reading or the service cannot be reached.
    """
    try:
        response = await client.get(
            "/v1/cv/spots/counts", headers={"X-Internal-Key": settings.INTERNAL_API_KEY}
        )
        response.raise_for_status()
        for lot in response.json():
            free, total, updated_at = lot["free"], lot["total"], lot["updated_at"]
            if lot["status"] != "live" or free is None or updated_at is None:
                continue
            if total > 0 and 0 <= free <= total:
                return Counts(free, total, datetime.fromtimestamp(updated_at, UTC), "live")
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        logger.debug("demo lot live counts unavailable (%s)", type(exc).__name__)
    return None


async def read_counts(client: httpx.AsyncClient, now: datetime) -> Counts | None:
    """Where the demo lot's numbers come from: swap this function for the real camera."""
    if FIXED_COUNTS is not None:
        return Counts(*FIXED_COUNTS, observed_at=now, origin="fixed")
    return await _live_counts(client) or recorded_counts(now)


@dataclass
class _SyncState:
    """What the sync task remembers: whether the demo lot was created, and the last counts written
    and when.
    """

    seeded: bool = False
    written: tuple[int, int, str] | None = None
    written_at: float = field(default=float("-inf"))


async def _sync_once(
    session_factory: async_sessionmaker[AsyncSession],
    client: httpx.AsyncClient,
    state: _SyncState,
) -> None:
    """One round of the demo-lot sync: create the demo lot on the first run, read the counts, and
    write a new snapshot when they changed (or as a regular heartbeat).
    """
    if not state.seeded:
        async with session_factory() as session:
            await seed_demo_lot(session)
        state.seeded = True
    counts = await read_counts(client, datetime.now(UTC))
    key = (counts.free, counts.total, counts.origin) if counts else None
    if key == state.written and time.monotonic() - state.written_at < HEARTBEAT_SECONDS:
        return
    async with session_factory() as session:
        await store_counts(session, counts)
    if (key and key[2]) != (state.written and state.written[2]):
        logger.info("demo lot counts source: %s", key[2] if key else "none")
    state.written, state.written_at = key, time.monotonic()


async def demo_lot_worker(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Seed once, then keep the counts current until cancelled. A failed round is retried."""
    state = _SyncState()
    async with httpx.AsyncClient(base_url=settings.CV_EDGE_SERVICE_URL, timeout=3.0) as client:
        while True:
            try:
                await _sync_once(session_factory, client, state)
            except Exception as exc:
                logger.warning("demo lot sync failed, retrying (%s)", type(exc).__name__)
            await asyncio.sleep(POLL_SECONDS)
