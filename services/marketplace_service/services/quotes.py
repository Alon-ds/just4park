import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, overload
from zoneinfo import ZoneInfo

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
JERUSALEM = ZoneInfo("Asia/Jerusalem")


def monthly_end(start_at: datetime) -> datetime:
    """Return the end of a monthly rental: 30 calendar days after the start, counted in Jerusalem time
    and returned in UTC.

    Raises ValueError if the start time has no timezone.
    """
    if start_at.tzinfo is None or start_at.utcoffset() is None:
        raise ValueError("start_at must be timezone-aware")
    local_start = start_at.astimezone(JERUSALEM)
    return (local_start + timedelta(days=30)).astimezone(UTC)


def package_interval_is_valid(
    package_type: PackageType, start_at: datetime, end_at: datetime
) -> bool:
    """Check that a package matches the requested time.

    Only monthly packages have a rule: they must last exactly 30 calendar days in Jerusalem. All
    other package types are always valid.
    """
    if package_type is not PackageType.MONTHLY:
        return True
    try:
        return end_at.astimezone(UTC) == monthly_end(start_at)
    except ValueError:
        return False


def _units(duration: timedelta, unit: timedelta) -> int:
    """Count the started units in a duration, rounding up. For example 61 minutes is 2 hours."""
    return -(-duration // unit)


def price_for(
    window: AvailabilityWindow | AvailabilityWindowCreate, start_at: datetime, end_at: datetime
) -> Decimal:
    """Calculate the price of a time range under one availability window.

    Hourly windows charge per started hour, daily windows per started day. Nightly and monthly
    windows have one fixed price. The result is rounded to 2 decimals.
    """
    duration = end_at - start_at
    if window.package_type is PackageType.HOURLY:
        total = window.price * _units(duration, timedelta(hours=1))
    elif window.package_type is PackageType.DAILY:
        total = window.price * _units(duration, timedelta(days=1))
    elif window.package_type is PackageType.MONTHLY:
        total = window.price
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
    """Choose the one availability window that prices the time range [start_at, end_at). Returns None
    if no window covers all of it.

    A window "covers" the range if it starts at or before the start and ends at or after the end.
    For an exact 30-day stay a monthly window is used. Otherwise the cheapest covering window wins.
    If prices are equal, fixed fields (start, end, type) decide, never the order of rows in the
    database.
    """
    covering = [
        window for window in windows if window.start_at <= start_at and end_at <= window.end_at
    ]
    valid_monthly = [
        window
        for window in covering
        if window.package_type is PackageType.MONTHLY
        and package_interval_is_valid(PackageType.MONTHLY, start_at, end_at)
    ]
    valid_non_monthly = [
        window for window in covering if window.package_type is not PackageType.MONTHLY
    ]
    candidates = valid_monthly or valid_non_monthly or covering
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda window: (
            price_for(window, start_at, end_at),
            window.start_at,
            window.end_at,
            window.package_type.value,
        ),
    )


def overlapping_bookings_stmt(
    listing_ids: list[uuid.UUID], start_at: datetime, end_at: datetime
) -> Select[Any]:
    """Build a database query for active bookings (held, confirmed or in use) of the given listings
    that overlap the time range.

    Touching ends do not count as overlap: a booking that ends exactly when the other starts is
    fine.
    """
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
    """Create and save a price quote for a driver.

    The start must not be in the past (a short grace time is allowed), the listing must exist and be
    active, one availability window must cover the whole time, and no active booking may overlap.
    The quote is valid for 15 minutes.
    """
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
    if not package_interval_is_valid(window.package_type, start_at, end_at):
        raise AppError(VALIDATION, "Monthly rentals must cover exactly 30 local calendar days", 422)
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
