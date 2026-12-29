import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.errors import FORBIDDEN, NOT_FOUND, AppError
from services.shared.models import Routine, User
from services.shared.schemas.user import RoutineCreate, RoutineOut


def to_out(r: Routine) -> RoutineOut:
    """Convert a routine to the response (the departure time as HH:MM)."""
    return RoutineOut(
        id=r.id,
        user_id=r.user_id,
        label=r.label,
        destination_lat=r.dest_lat,
        destination_lon=r.dest_lon,
        day_of_week=r.day_of_week,
        departure_time=f"{r.hour:02d}:{r.minute:02d}",
        city=r.city,
        enabled=r.enabled,
        origin_lat=r.origin_lat,
        origin_lon=r.origin_lon,
        days_of_week=r.days_of_week,
        duration_minutes=r.duration_minutes,
        max_budget_agorot=r.max_budget_agorot,
        radius_m=r.radius_m,
        parking_kind=r.parking_kind,
    )


def _apply(r: Routine, data: RoutineCreate, *, preserve_omitted: bool = False) -> None:
    """Copy the request fields to the routine. A legacy client that only changes the day resets the
    multi-day schedule.
    """
    # A legacy client that moves the routine to another day means the whole schedule.
    if (
        preserve_omitted
        and "days_of_week" not in data.model_fields_set
        and data.day_of_week != r.day_of_week
    ):
        r.days_of_week = None
    r.label = data.label
    r.dest_lat = data.destination_lat
    r.dest_lon = data.destination_lon
    r.day_of_week = data.day_of_week
    r.hour = int(data.departure_time[:2])
    r.minute = int(data.departure_time[3:])
    optional_fields = (
        "enabled",
        "origin_lat",
        "origin_lon",
        "days_of_week",
        "duration_minutes",
        "max_budget_agorot",
        "radius_m",
        "parking_kind",
    )
    for field in optional_fields:
        if not preserve_omitted or field in data.model_fields_set:
            setattr(r, field, getattr(data, field))


async def _owned(session: AsyncSession, user: User, routine_id: uuid.UUID) -> Routine:
    """The routine if it belongs to the user: 404 when it does not exist and 403 when it is another
    user's.
    """
    routine = await session.get(Routine, routine_id)
    if routine is None:
        raise AppError(NOT_FOUND, "Routine not found", 404)
    if routine.user_id != user.id:
        raise AppError(FORBIDDEN, "Routine belongs to another user", 403)
    return routine


async def list_routines(session: AsyncSession, user: User) -> list[Routine]:
    """The user's routines, ordered by day and hour."""
    result = await session.execute(
        select(Routine)
        .where(Routine.user_id == user.id)
        .order_by(Routine.day_of_week, Routine.hour)
    )
    return list(result.scalars())


async def create_routine(session: AsyncSession, user: User, data: RoutineCreate) -> Routine:
    """Create and save a routine."""
    routine = Routine(user_id=user.id)
    _apply(routine, data)
    session.add(routine)
    await session.commit()
    return routine


async def update_routine(
    session: AsyncSession, user: User, routine_id: uuid.UUID, data: RoutineCreate
) -> Routine:
    """Update one of the user's routines; fields the client left out are kept."""
    routine = await _owned(session, user, routine_id)
    _apply(routine, data, preserve_omitted=True)
    await session.commit()
    return routine


async def delete_routine(session: AsyncSession, user: User, routine_id: uuid.UUID) -> None:
    """Delete one of the user's routines."""
    routine = await _owned(session, user, routine_id)
    await session.delete(routine)
    await session.commit()
