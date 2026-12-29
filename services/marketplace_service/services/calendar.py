"""Driver-facing day/night calendar for a private listing.

Only slot states and the listing's own prices leave this module: never booking ids,
driver ids or amounts other drivers paid.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services.listings import is_rentable
from services.marketplace_service.services.quotes import overlapping_bookings_stmt
from services.marketplace_service.services.slots import Slot, slot_bounds
from services.shared.errors import NOT_FOUND, VALIDATION, AppError
from services.shared.models import AvailabilityWindow, Booking, Listing, ListingState, PackageType
from services.shared.schemas.listing import CalendarDayOut, ListingCalendarOut, SlotState

MAX_CALENDAR_DAYS = 400
SLOT_PACKAGE = {Slot.DAY: PackageType.DAILY, Slot.NIGHT: PackageType.NIGHTLY}


@dataclass(frozen=True)
class SlotInfo:
    """The state of one slot of a day (free, booked or closed) and its price."""

    state: SlotState
    price: Decimal | None


def slot_info(
    listing: Listing,
    windows: Sequence[AvailabilityWindow],
    bookings: Sequence[Booking],
    day: date,
    slot: Slot,
) -> SlotInfo:
    """Return the state and price of one slot (a day or night of one date).

    The state is "booked" if any booking overlaps it (this wins over everything), "closed" if the
    listing is not active or rentable or no window covers the slot, and "free" otherwise. The price
    is given only when the slot is free (the lowest price of the covering windows).
    """
    start, end = slot_bounds(day, slot)
    if any(b.start_at < end and b.end_at > start for b in bookings):
        return SlotInfo("booked", None)
    if listing.state is not ListingState.ACTIVE or not is_rentable(
        listing.parking_right_type, listing.rental_eligibility
    ):
        return SlotInfo("closed", None)
    package = SLOT_PACKAGE[slot]
    prices = [
        w.price
        for w in windows
        if w.package_type is package and w.start_at <= start and end <= w.end_at
    ]
    if not prices:
        return SlotInfo("closed", None)
    return SlotInfo("free", min(prices))


async def load_listing_slots_context(
    session: AsyncSession, listing_id: uuid.UUID, start: date, end: date
) -> tuple[Listing, list[AvailabilityWindow], list[Booking]]:
    """Listing, its windows, and active bookings overlapping any slot from ``start`` to ``end``."""
    listing = await session.get(Listing, listing_id)
    if listing is None:
        raise AppError(NOT_FOUND, "Listing not found", 404)
    span_start: datetime = slot_bounds(start, Slot.DAY)[0]
    span_end: datetime = slot_bounds(end, Slot.NIGHT)[1]
    windows = list(
        (
            await session.execute(
                select(AvailabilityWindow).where(AvailabilityWindow.listing_id == listing_id)
            )
        )
        .scalars()
        .all()
    )
    bookings = list(
        (await session.execute(overlapping_bookings_stmt([listing_id], span_start, span_end)))
        .scalars()
        .all()
    )
    return listing, windows, bookings


def monthly_price(windows: Sequence[AvailabilityWindow]) -> Decimal | None:
    """Return the lowest monthly price among the windows, or None if there is no monthly window."""
    prices = [w.price for w in windows if w.package_type is PackageType.MONTHLY]
    return min(prices) if prices else None


async def listing_calendar(
    session: AsyncSession, listing_id: uuid.UUID, start: date, end: date
) -> ListingCalendarOut:
    """The calendar of a listing for a date range: for each date, the state and price of the day
    and the night slots. The range is limited, and an end before the start is rejected.
    """
    if end < start:
        raise AppError(VALIDATION, "'to' must not be before 'from'", 422)
    count = (end - start).days + 1
    if count > MAX_CALENDAR_DAYS:
        raise AppError(
            VALIDATION, f"calendar range may cover at most {MAX_CALENDAR_DAYS} days", 422
        )
    listing, windows, bookings = await load_listing_slots_context(session, listing_id, start, end)
    days = []
    for i in range(count):
        day = start + timedelta(days=i)
        d = slot_info(listing, windows, bookings, day, Slot.DAY)
        n = slot_info(listing, windows, bookings, day, Slot.NIGHT)
        days.append(
            CalendarDayOut(
                date=day, day=d.state, night=n.state, day_price=d.price, night_price=n.price
            )
        )
    return ListingCalendarOut(
        listing_id=listing.id, monthly_price=monthly_price(windows), days=days
    )
