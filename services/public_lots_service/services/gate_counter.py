"""Running car count per lot from gate-camera events (cv-edge-service)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.errors import FORBIDDEN, NOT_FOUND, AppError
from services.shared.models import (
    GateEvent,
    GateEventType,
    LotStatus,
    OccupancySnapshot,
    PublicLot,
    User,
)

CV_SOURCE = "cv"
CV_NOT_ENABLED = "CV_NOT_ENABLED"
# Occupied share from which a counted lot shows "few spots left" (free share at or below 25%).
LIMITED_RATIO = 0.75


@dataclass(frozen=True)
class CountState:
    """Current gate count of a lot: capacity, number of cars inside, the derived status, and
    whether the last event was applied.
    """

    lot_id: str
    capacity: int
    occupied: int
    status: LotStatus
    applied: bool = True

    @property
    def free_spots(self) -> int:
        """Free spots: capacity minus occupied."""
        return self.capacity - self.occupied


def status_for(occupied: int | None, capacity: int | None) -> LotStatus:
    """Turn a car count into a lot status.

    FULL when occupied is at least the capacity, LIMITED when at least 75% is occupied, otherwise
    AVAILABLE. If a count or the capacity is missing (or the capacity is 0), the status is UNKNOWN.
    """
    if occupied is None or capacity is None or capacity <= 0:
        return LotStatus.UNKNOWN
    if occupied >= capacity:
        return LotStatus.FULL
    if occupied / capacity >= LIMITED_RATIO:
        return LotStatus.LIMITED
    return LotStatus.AVAILABLE


def _snapshot(state: CountState, at: datetime, confidence: float) -> OccupancySnapshot:
    """Build an occupancy snapshot from the gate count, marked with the camera as its source."""
    return OccupancySnapshot(
        lot_id=state.lot_id,
        observed_at=at,
        fetched_at=datetime.now(UTC),
        status=state.status,
        confidence=confidence,
        source=CV_SOURCE,
        free_spots=state.free_spots,
    )


async def require_gate_operator(
    session: AsyncSession, lot_id: str, user_id: uuid.UUID, *, lock: bool = False
) -> PublicLot:
    """Load the lot and make sure this user is its assigned gate operator.

    Raises 404 if the lot does not exist and 403 if the user is not the operator. A "host" role
    alone is not enough. With `lock=True` the row is locked for update.
    """
    stmt = select(PublicLot).where(PublicLot.id == lot_id)
    if lock:
        stmt = stmt.with_for_update()
    lot = (await session.execute(stmt)).scalar_one_or_none()
    if lot is None:
        raise AppError(NOT_FOUND, "Lot not found", 404)
    if lot.gate_operator_id != user_id:
        raise AppError(FORBIDDEN, "Not authorized to manage this parking lot", 403)
    return lot


async def configure(
    session: AsyncSession,
    lot_id: str,
    *,
    operator_id: uuid.UUID,
    enabled: bool,
    capacity: int,
    occupied: int,
) -> CountState:
    """Turn gate counting on or off for a lot and set its capacity and current number of cars.

    Only the assigned operator may do it. Raises a 422 error if the cars exceed the capacity. Saves
    the change (commits).
    """
    if occupied > capacity:
        raise AppError("VALIDATION", "occupied cannot exceed capacity", 422)
    lot = await require_gate_operator(session, lot_id, operator_id, lock=True)
    lot.cv_enabled = enabled
    lot.capacity = capacity
    lot.occupied_count = occupied
    state = CountState(lot.id, capacity, occupied, status_for(occupied, capacity))
    if enabled:
        lot.status = state.status
        session.add(_snapshot(state, datetime.now(UTC), 1.0))
    await session.commit()
    return state


async def apply_event(
    session: AsyncSession,
    lot_id: str,
    *,
    event_id: uuid.UUID,
    operator_id: uuid.UUID,
    type: GateEventType,
    occurred_at: datetime,
    confidence: float,
) -> CountState:
    """Apply one car crossing (enter or exit) to the lot's count, and save it.

    An event id that was already used changes nothing, so a retry is safe. The count is kept between
    0 and the capacity, so a camera that misses a car can never create a negative count or more cars
    than spots.
    """
    # Serialize authorization, revocation, and count updates on the same lot row.
    lot = await require_gate_operator(session, lot_id, operator_id, lock=True)
    operator = await session.get(User, operator_id)
    if operator is None or "host" not in operator.roles:
        raise AppError(FORBIDDEN, "Not authorized to manage this parking lot", 403)
    if not lot.cv_enabled or lot.capacity is None:
        raise AppError(CV_NOT_ENABLED, "Gate counting is not enabled for this lot", 409)

    delta = 1 if type == GateEventType.ENTERED else -1
    # Lock the row and move the count in one statement, so concurrent events serialise.
    row = (
        await session.execute(
            update(PublicLot)
            .where(PublicLot.id == lot_id, PublicLot.cv_enabled.is_(True))
            .values(
                occupied_count=func.least(
                    PublicLot.capacity,
                    func.greatest(0, func.coalesce(PublicLot.occupied_count, 0) + delta),
                )
            )
            .returning(PublicLot.occupied_count, PublicLot.capacity)
        )
    ).one_or_none()
    if row is None or row.capacity is None:
        await session.rollback()
        raise AppError(CV_NOT_ENABLED, "Gate counting is not enabled for this lot", 409)
    occupied, capacity = int(row.occupied_count), int(row.capacity)

    inserted = (
        await session.execute(
            insert(GateEvent)
            .values(
                id=event_id,
                lot_id=lot_id,
                type=type,
                occurred_at=occurred_at,
                confidence=confidence,
                occupied_after=occupied,
            )
            .on_conflict_do_nothing(index_elements=["id"])
            .returning(GateEvent.id)
        )
    ).scalar_one_or_none()
    if inserted is None:
        # Duplicate delivery: undo the count change and report the current state.
        await session.rollback()
        await session.refresh(lot)
        current = lot.occupied_count or 0
        return CountState(lot_id, capacity, current, status_for(current, capacity), applied=False)

    state = CountState(lot_id, capacity, occupied, status_for(occupied, capacity))
    await session.execute(
        update(PublicLot).where(PublicLot.id == lot_id).values(status=state.status)
    )
    session.add(_snapshot(state, occurred_at, confidence))
    await session.commit()
    return state


async def cv_enabled_ids(session: AsyncSession, ids: list[str]) -> set[str]:
    """The ids, among the given ones, of lots that have camera counting turned on."""
    if not ids:
        return set()
    rows = await session.execute(
        select(PublicLot.id).where(PublicLot.id.in_(ids), PublicLot.cv_enabled.is_(True))
    )
    return set(rows.scalars())
