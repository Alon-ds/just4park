import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.errors import FORBIDDEN, NOT_FOUND, AppError
from services.shared.models import SavedLocation, User
from services.shared.schemas.user import SavedLocationCreate, SavedLocationOut


def to_out(loc: SavedLocation) -> SavedLocationOut:
    """Convert a saved location to the response."""
    return SavedLocationOut(
        id=loc.id,
        slot=loc.slot,
        name=loc.name,
        address=loc.address,
        lat=loc.lat,
        lon=loc.lon,
    )


async def _owned(session: AsyncSession, user: User, loc_id: uuid.UUID) -> SavedLocation:
    """The saved location if it belongs to the user: 404 when it does not exist and 403 when it is
    another user's.
    """
    loc = await session.get(SavedLocation, loc_id)
    if loc is None:
        raise AppError(NOT_FOUND, "Saved location not found", 404)
    if loc.user_id != user.id:
        raise AppError(FORBIDDEN, "Saved location belongs to another user", 403)
    return loc


async def list_saved_locations(session: AsyncSession, user: User) -> list[SavedLocation]:
    """The user's saved locations, oldest first."""
    result = await session.execute(
        select(SavedLocation)
        .where(SavedLocation.user_id == user.id)
        .order_by(SavedLocation.created_at)
    )
    return list(result.scalars())


async def upsert_saved_location(
    session: AsyncSession, user: User, data: SavedLocationCreate
) -> SavedLocation:
    """Create a location; writing an occupied home/work slot updates that row in place.

    The slot case is a single ``INSERT ... ON CONFLICT DO UPDATE`` so concurrent writers
    cannot create duplicates, and the existing row keeps its id.
    """
    values = {"name": data.name, "address": data.address, "lat": data.lat, "lon": data.lon}
    stmt = insert(SavedLocation).values(user_id=user.id, slot=data.slot, **values)
    if data.slot is not None:
        stmt = stmt.on_conflict_do_update(
            index_elements=[SavedLocation.user_id, SavedLocation.slot],
            index_where=SavedLocation.slot.is_not(None),
            set_=values,
        )
    loc = (
        await session.execute(
            stmt.returning(SavedLocation), execution_options={"populate_existing": True}
        )
    ).scalar_one()
    await session.commit()
    return loc


async def update_saved_location(
    session: AsyncSession, user: User, loc_id: uuid.UUID, data: SavedLocationCreate
) -> SavedLocation:
    """Update the name, address and position of a location. Its slot (home or work) cannot be
    changed.
    """
    loc = await _owned(session, user, loc_id)
    loc.name = data.name
    loc.address = data.address
    loc.lat = data.lat
    loc.lon = data.lon
    # slot is immutable after creation
    await session.commit()
    return loc


async def delete_saved_location(session: AsyncSession, user: User, loc_id: uuid.UUID) -> None:
    """Delete one of the user's saved locations."""
    loc = await _owned(session, user, loc_id)
    await session.delete(loc)
    await session.commit()
