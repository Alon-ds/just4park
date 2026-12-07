import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, overload

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services import clock
from services.shared.errors import CONFLICT, NOT_FOUND, VALIDATION, AppError
from services.shared.models import (
    AvailabilityWindow,
    Booking,
    BookingStatus,
    Listing,
    ListingState,
    PackageType,
    Quote,
)
from services.shared.schemas.listing import AvailabilityWindowCreate

NOT_AVAILABLE = "NOT_AVAILABLE"
QUOTE_TTL = timedelta(minutes=15)
PAST_START_GRACE = timedelta(minutes=5)
RATE_VERSION = "v1"
ACTIVE_BOOKING_STATUSES = (BookingStatus.HELD, BookingStatus.CONFIRMED, BookingStatus.IN_USE)
CENT = Decimal("0.01")


def _units(duration: timedelta, unit: timedelta) -> int:
    """Number of started units (ceiling division)."""
    return -(-duration // unit)


def price_for(window: AvailabilityWindow, start_at: datetime, end_at: datetime) -> Decimal:
    duration = end_at - start_at
    if window.package_type is PackageType.HOURLY:
        total = window.price * _units(duration, timedelta(hours=1))
    elif window.package_type is PackageType.DAILY:
        total = window.price * _units(duration, timedelta(days=1))
    else:  # nightly: flat price per window
        total = window.price
    return total.quantize(CENT)


@overload
def covering_window(
    windows: Sequence[AvailabilityWindow], start_at: datetime, end_at: datetime
) -> AvailabilityWindow | None: ...


@overload
def covering_window(
    windows: Sequence[AvailabilityWindowCreate], start_at: datetime, end_at: datetime
) -> AvailabilityWindowCreate | None: ...


def covering_window(
    windows: Sequence[AvailabilityWindow | AvailabilityWindowCreate],
    start_at: datetime,
    end_at: datetime,
) -> AvailabilityWindow | AvailabilityWindowCreate | None:
    """The first single window containing [start_at, end_at)."""
    for window in sorted(windows, key=lambda w: w.start_at):
        if window.start_at <= start_at and end_at <= window.end_at:
            return window
    return None


def overlapping_bookings_stmt(
    listing_ids: list[uuid.UUID], start_at: datetime, end_at: datetime
) -> Select[Any]:
    """Active bookings intersecting the half-open interval [start_at, end_at)."""
    return select(Booking).where(
        Booking.listing_id.in_(listing_ids),
        Booking.status.in_(ACTIVE_BOOKING_STATUSES),
        Booking.start_at < end_at,
        Booking.end_at > start_at,
    )


async def create_quote(
    session: AsyncSession,
    driver_id: uuid.UUID,
    listing_id: uuid.UUID,
    start_at: datetime,
    end_at: datetime,
) -> Quote:
    if start_at < clock.utcnow() - PAST_START_GRACE:
        raise AppError(VALIDATION, "start_at must not be in the past", 422)
    listing = await session.get(Listing, listing_id)
    if listing is None:
        raise AppError(NOT_FOUND, "Listing not found", 404)
    if listing.state is not ListingState.ACTIVE:
        raise AppError(NOT_AVAILABLE, "Listing is not available", 422)
    windows = list(
        (
            await session.execute(
                select(AvailabilityWindow).where(AvailabilityWindow.listing_id == listing_id)
            )
        )
        .scalars()
        .all()
    )
    window = covering_window(windows, start_at, end_at)
    if window is None:
        raise AppError(NOT_AVAILABLE, "Requested time is outside the listing's availability", 422)
    conflict = await session.execute(overlapping_bookings_stmt([listing_id], start_at, end_at))
    if conflict.first() is not None:
        raise AppError(CONFLICT, "Requested time is already booked", 409)
    quote = Quote(
        listing_id=listing_id,
        driver_id=driver_id,
        start_at=start_at,
        end_at=end_at,
        total=price_for(window, start_at, end_at),
        expires_at=clock.utcnow() + QUOTE_TTL,
        rate_version=RATE_VERSION,
    )
    session.add(quote)
    await session.commit()
    return quote
