import uuid
from typing import NoReturn

from sqlalchemy import ColumnElement, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services import clock
from services.marketplace_service.services.listings import BLOCKED_PARKING_RIGHTS, ELIGIBLE_RENTAL
from services.marketplace_service.services.quotes import (
    NOT_AVAILABLE,
    covering_window,
    overlapping_bookings_stmt,
)
from services.shared.errors import CONFLICT, EXPIRED, FORBIDDEN, NOT_FOUND, AppError
from services.shared.models import (
    AvailabilityWindow,
    Booking,
    BookingStatus,
    Listing,
    ListingState,
    Payment,
    PaymentStatus,
    Quote,
)
from services.shared.models.booking import BOOKING_NO_OVERLAP
from services.shared.schemas.booking import BookingOut

PAYMENT_PROVIDER = "mock"
IDEMPOTENCY_CONSTRAINT = "bookings_idempotency_key_key"


def _constraint_name(exc: IntegrityError) -> str | None:
    """Constraint behind an IntegrityError (asyncpg exposes it on the wrapped driver error)."""
    orig = exc.orig
    for err in (orig, getattr(orig, "__cause__", None)):
        name = getattr(err, "constraint_name", None)
        if name:
            return str(name)
    return None


def raise_for_integrity_error(exc: IntegrityError) -> NoReturn:
    """Map a booking-insert race to the right 409; anything unexpected propagates (500)."""
    name = _constraint_name(exc)
    if name == BOOKING_NO_OVERLAP:
        raise AppError(CONFLICT, "Requested time is already booked", 409) from exc
    if name == IDEMPOTENCY_CONSTRAINT:
        raise AppError(
            CONFLICT, "A booking with this idempotency key is already being processed", 409
        ) from exc
    raise exc


async def _booking_out(session: AsyncSession, booking: Booking) -> BookingOut:
    listing = await session.get(Listing, booking.listing_id)
    payment = (
        await session.execute(select(Payment).where(Payment.booking_id == booking.id))
    ).scalar_one()
    assert listing is not None
    return _to_out(booking, listing, payment)


def _to_out(booking: Booking, listing: Listing, payment: Payment) -> BookingOut:
    return BookingOut(
        id=booking.id,
        listing_id=booking.listing_id,
        start_at=booking.start_at,
        end_at=booking.end_at,
        status=booking.status.value,
        payment_status=payment.status.value,
        nav_lat=listing.lat,
        nav_lon=listing.lon,
        total=payment.amount,
    )


async def _list_out(session: AsyncSession, *where: ColumnElement[bool]) -> list[BookingOut]:
    rows = await session.execute(
        select(Booking, Listing, Payment)
        .join(Listing, Listing.id == Booking.listing_id)
        .join(Payment, Payment.booking_id == Booking.id)
        .where(*where)
        .order_by(Booking.start_at.desc(), Booking.id)
    )
    return [_to_out(b, lst, p) for b, lst, p in rows.all()]


async def list_driver_bookings(session: AsyncSession, driver_id: uuid.UUID) -> list[BookingOut]:
    return await _list_out(session, Booking.driver_id == driver_id)


async def list_listing_bookings(
    session: AsyncSession,
    host_id: uuid.UUID,
    listing_id: uuid.UUID,
    status: BookingStatus | None = None,
) -> list[BookingOut]:
    listing = await session.get(Listing, listing_id)
    if listing is None:
        raise AppError(NOT_FOUND, "Listing not found", 404)
    if listing.host_id != host_id:
        raise AppError(FORBIDDEN, "Not your listing", 403)
    filters: list[ColumnElement[bool]] = [Booking.listing_id == listing_id]
    if status is not None:
        filters.append(Booking.status == status)
    return await _list_out(session, *filters)


async def _replay(
    session: AsyncSession, key: str, driver_id: uuid.UUID, quote_id: uuid.UUID
) -> BookingOut | None:
    """Idempotent replay of ``key``; a key bound to another driver or quote is a conflict."""
    existing = (
        await session.execute(select(Booking).where(Booking.idempotency_key == key))
    ).scalar_one_or_none()
    if existing is None:
        return None
    if existing.driver_id != driver_id or existing.quote_id != quote_id:
        raise AppError(CONFLICT, "Idempotency key already used for a different request", 409)
    return await _booking_out(session, existing)


async def create_booking(
    session: AsyncSession, driver_id: uuid.UUID, quote_id: uuid.UUID, idempotency_key: str
) -> tuple[BookingOut, bool]:
    """Returns ``(booking, created)``; ``created`` is False for an idempotent replay."""
    quote = await session.get(Quote, quote_id)
    if quote is None:
        raise AppError(NOT_FOUND, "Quote not found", 404)
    if quote.driver_id != driver_id:
        raise AppError(FORBIDDEN, "Not your quote", 403)

    # Serialize all bookings of this listing. Locking only overlapping booking rows would not
    # stop two concurrent inserts when none exist yet; the listing row is always there.
    listing = (
        await session.execute(
            select(Listing).where(Listing.id == quote.listing_id).with_for_update()
        )
    ).scalar_one()

    replay = await _replay(session, idempotency_key, driver_id, quote_id)
    if replay is not None:
        await session.rollback()  # release the listing lock
        return replay, False
    if quote.expires_at <= clock.utcnow():
        await session.rollback()
        raise AppError(EXPIRED, "Quote has expired", 410)
    if listing.state is not ListingState.ACTIVE:
        await session.rollback()
        raise AppError(NOT_AVAILABLE, "Listing is not available", 422)
    windows = list(
        (
            await session.execute(
                select(AvailabilityWindow).where(AvailabilityWindow.listing_id == quote.listing_id)
            )
        )
        .scalars()
        .all()
    )
    if covering_window(windows, quote.start_at, quote.end_at) is None:
        await session.rollback()
        raise AppError(
            NOT_AVAILABLE, "Requested time is no longer within the listing's availability", 422
        )
    clash = await session.execute(
        overlapping_bookings_stmt(
            [quote.listing_id], quote.start_at, quote.end_at
        ).with_for_update()
    )
    if clash.first() is not None:
        await session.rollback()
        raise AppError(CONFLICT, "Requested time is already booked", 409)

    booking = Booking(
        listing_id=quote.listing_id,
        driver_id=driver_id,
        start_at=quote.start_at,
        end_at=quote.end_at,
        status=BookingStatus.CONFIRMED,
        idempotency_key=idempotency_key,
        quote_id=quote_id,
    )
    session.add(booking)
    try:
        await session.flush()
        session.add(
            Payment(
                booking_id=booking.id,
                amount=quote.total,
                status=PaymentStatus.PAID,
                provider=PAYMENT_PROVIDER,
            )
        )
        await session.commit()
    except IntegrityError as exc:
        # Backstop: the exclusion constraint (or the unique key) rejected a racing insert.
        await session.rollback()
        raise_for_integrity_error(exc)
    return await _booking_out(session, booking), True


async def create_booking_request(
    session: AsyncSession, driver_id: uuid.UUID, quote_id: uuid.UUID, idempotency_key: str
) -> tuple[BookingOut, bool]:
    """Create a host-approved request without reserving or charging the interval."""
    quote = await session.get(Quote, quote_id)
    if quote is None:
        raise AppError(NOT_FOUND, "Quote not found", 404)
    if quote.driver_id != driver_id:
        raise AppError(FORBIDDEN, "Not your quote", 403)
    listing = (
        await session.execute(
            select(Listing).where(Listing.id == quote.listing_id).with_for_update()
        )
    ).scalar_one()
    replay = await _replay(session, idempotency_key, driver_id, quote_id)
    if replay is not None:
        await session.rollback()
        return replay, False
    if quote.expires_at <= clock.utcnow():
        await session.rollback()
        raise AppError(EXPIRED, "Quote has expired", 410)
    if listing.state is not ListingState.ACTIVE:
        await session.rollback()
        raise AppError(NOT_AVAILABLE, "Listing is not available", 422)
    windows = list(
        (
            await session.execute(
                select(AvailabilityWindow).where(AvailabilityWindow.listing_id == quote.listing_id)
            )
        )
        .scalars()
        .all()
    )
    if covering_window(windows, quote.start_at, quote.end_at) is None:
        await session.rollback()
        raise AppError(
            NOT_AVAILABLE, "Requested time is no longer within the listing's availability", 422
        )
    booking = Booking(
        listing_id=quote.listing_id,
        driver_id=driver_id,
        start_at=quote.start_at,
        end_at=quote.end_at,
        status=BookingStatus.PENDING,
        idempotency_key=idempotency_key,
        quote_id=quote_id,
    )
    session.add(booking)
    try:
        await session.flush()
        session.add(
            Payment(
                booking_id=booking.id,
                amount=quote.total,
                status=PaymentStatus.PENDING,
                provider=PAYMENT_PROVIDER,
            )
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise_for_integrity_error(exc)
    return await _booking_out(session, booking), True


async def _get_host_booking(
    session: AsyncSession, host_id: uuid.UUID, booking_id: uuid.UUID
) -> Booking:
    booking = (
        await session.execute(
            select(Booking)
            .join(Listing, Listing.id == Booking.listing_id)
            .where(Booking.id == booking_id, Listing.host_id == host_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if booking is None:
        raise AppError(NOT_FOUND, "Booking request not found", 404)
    return booking


async def approve_booking_request(
    session: AsyncSession, host_id: uuid.UUID, booking_id: uuid.UUID
) -> BookingOut:
    booking = await _get_host_booking(session, host_id, booking_id)
    if booking.status is not BookingStatus.PENDING:
        current = booking.status.value
        await session.rollback()
        raise AppError(CONFLICT, f"Cannot approve a {current} request", 409)
    if booking.end_at <= clock.utcnow():
        booking.status = BookingStatus.DECLINED
        payment = (
            await session.execute(select(Payment).where(Payment.booking_id == booking.id))
        ).scalar_one()
        payment.status = PaymentStatus.FAILED
        await session.commit()
        raise AppError(EXPIRED, "Booking request has expired", 410)
    # Serialize approvals for one listing before checking the active interval.
    listing = (
        await session.execute(
            select(Listing).where(Listing.id == booking.listing_id).with_for_update()
        )
    ).scalar_one()
    if (
        listing.state is not ListingState.ACTIVE
        or listing.parking_right_type in BLOCKED_PARKING_RIGHTS
        or listing.rental_eligibility != ELIGIBLE_RENTAL
    ):
        await session.rollback()
        raise AppError(NOT_AVAILABLE, "Listing is no longer available for booking", 422)
    if booking.start_at <= clock.utcnow():
        booking.status = BookingStatus.DECLINED
        payment = (
            await session.execute(select(Payment).where(Payment.booking_id == booking.id))
        ).scalar_one()
        payment.status = PaymentStatus.FAILED
        await session.commit()
        raise AppError(EXPIRED, "Booking request has expired", 410)
    windows = list(
        (
            await session.execute(
                select(AvailabilityWindow).where(
                    AvailabilityWindow.listing_id == booking.listing_id
                )
            )
        )
        .scalars()
        .all()
    )
    if covering_window(windows, booking.start_at, booking.end_at) is None:
        await session.rollback()
        raise AppError(
            NOT_AVAILABLE, "Requested time is no longer within the listing's availability", 422
        )
    if (
        await session.execute(
            overlapping_bookings_stmt([booking.listing_id], booking.start_at, booking.end_at)
        )
    ).first():
        await session.rollback()
        raise AppError(CONFLICT, "Requested time is already booked", 409)
    booking.status = BookingStatus.CONFIRMED
    payment = (
        await session.execute(select(Payment).where(Payment.booking_id == booking.id))
    ).scalar_one()
    payment.status = PaymentStatus.PAID
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise_for_integrity_error(exc)
    return await _booking_out(session, booking)


async def decline_booking_request(
    session: AsyncSession, host_id: uuid.UUID, booking_id: uuid.UUID
) -> BookingOut:
    booking = await _get_host_booking(session, host_id, booking_id)
    if booking.status is not BookingStatus.PENDING:
        current = booking.status.value
        await session.rollback()
        raise AppError(CONFLICT, f"Cannot decline a {current} request", 409)
    booking.status = BookingStatus.DECLINED
    await session.commit()
    return await _booking_out(session, booking)


async def cancel_booking(
    session: AsyncSession, user_id: uuid.UUID, booking_id: uuid.UUID
) -> BookingOut:
    booking = (
        await session.execute(select(Booking).where(Booking.id == booking_id).with_for_update())
    ).scalar_one_or_none()
    if booking is None:
        raise AppError(NOT_FOUND, "Booking not found", 404)
    if booking.driver_id != user_id:
        await session.rollback()
        raise AppError(FORBIDDEN, "Not your booking", 403)
    if booking.status not in (BookingStatus.PENDING, BookingStatus.CONFIRMED):
        current = booking.status.value
        await session.rollback()
        raise AppError(CONFLICT, f"Cannot cancel a {current} booking", 409)
    was_confirmed = booking.status is BookingStatus.CONFIRMED
    booking.status = BookingStatus.CANCELLED
    payment = (
        await session.execute(select(Payment).where(Payment.booking_id == booking.id))
    ).scalar_one()
    payment.status = PaymentStatus.REFUNDED if was_confirmed else PaymentStatus.FAILED
    await session.commit()
    return await _booking_out(session, booking)
