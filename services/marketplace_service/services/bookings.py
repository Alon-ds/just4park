import uuid
from datetime import datetime
from decimal import Decimal
from typing import NoReturn

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services import clock
from services.marketplace_service.services.calendar import (
    load_listing_slots_context,
    monthly_price,
    slot_info,
)
from services.marketplace_service.services.listings import is_rentable
from services.marketplace_service.services.quotes import (
    ACTIVE_BOOKING_STATUSES,
    JERUSALEM,
    NOT_AVAILABLE,
    covering_window,
    overlapping_bookings_stmt,
    package_interval_is_valid,
)
from services.marketplace_service.services.slots import Slot, range_total, slot_bounds, slot_dates
from services.shared.config import settings
from services.shared.errors import CONFLICT, EXPIRED, FORBIDDEN, NOT_FOUND, VALIDATION, AppError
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
from services.shared.models.booking import BOOKING_DRIVER_NO_OVERLAP, BOOKING_NO_OVERLAP
from services.shared.schemas.booking import BookingOut, SlotRangeBookingCreate, SlotRangeBookingOut

PAYMENT_PROVIDER = "mock"
IDEMPOTENCY_CONSTRAINT = "bookings_idempotency_key_key"
INSTANT_IDEMPOTENCY_PREFIX = "instant:"
REQUEST_IDEMPOTENCY_PREFIX = "request:"


def _constraint_name(exc: IntegrityError) -> str | None:
    """Find the name of the database rule (constraint) that caused an IntegrityError, or None if it
    cannot be found.
    """
    orig = exc.orig
    for err in (orig, getattr(orig, "__cause__", None)):
        name = getattr(err, "constraint_name", None)
        if name:
            return str(name)
    return None


def raise_for_integrity_error(exc: IntegrityError) -> NoReturn:
    """Turn a database "conflict" error into a clear API error (409).

    The database has rules that stop double bookings. If two requests race and one breaks a rule,
    this explains why: "Requested time is already booked", "Driver already has an overlapping
    reservation", or "A booking with this idempotency key is already being processed". Any other
    error is raised again unchanged (it becomes a 500).
    """
    name = _constraint_name(exc)
    if name == BOOKING_NO_OVERLAP:
        raise AppError(CONFLICT, "Requested time is already booked", 409) from exc
    if name == BOOKING_DRIVER_NO_OVERLAP:
        raise AppError(CONFLICT, "Driver already has an overlapping reservation", 409) from exc
    if name == IDEMPOTENCY_CONSTRAINT:
        raise AppError(
            CONFLICT, "A booking with this idempotency key is already being processed", 409
        ) from exc
    raise exc


async def _driver_has_overlap(
    session: AsyncSession,
    driver_id: uuid.UUID,
    start_at: datetime,
    end_at: datetime,
) -> bool:
    """Return True if the driver already has a booking (held, confirmed or in use) that overlaps the
    given time range.
    """
    conflict = await session.scalar(
        select(Booking.id)
        .where(
            Booking.driver_id == driver_id,
            Booking.status.in_((BookingStatus.HELD, BookingStatus.CONFIRMED, BookingStatus.IN_USE)),
            Booking.start_at < end_at,
            Booking.end_at > start_at,
        )
        .limit(1)
    )
    return conflict is not None


async def _lock_driver_booking_changes(session: AsyncSession, driver_id: uuid.UUID) -> None:
    """Take a database lock for this driver, so two requests of the same driver cannot change bookings
    at the same moment.

    It is taken first, before locking the listing, so the locks are always in the same order and
    cannot deadlock.
    """
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"booking-driver:{driver_id}", 0)))
    )


async def _booking_out(session: AsyncSession, booking: Booking) -> BookingOut:
    """Build the booking response: the booking with its listing and payment."""
    listing = await session.get(Listing, booking.listing_id)
    payment = (
        await session.execute(select(Payment).where(Payment.booking_id == booking.id))
    ).scalar_one()
    assert listing is not None
    return _to_out(booking, listing, payment)


def _to_out(booking: Booking, listing: Listing, payment: Payment) -> BookingOut:
    """Convert a booking, its listing and its payment to the response (status, times, total and the
    navigation point).
    """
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
        created_at=booking.created_at,
        booking_group_id=booking.booking_group_id,
    )


async def _list_out(session: AsyncSession, *where: ColumnElement[bool]) -> list[BookingOut]:
    """Query bookings joined with their listings and payments, newest first, and return them as
    responses.
    """
    rows = await session.execute(
        select(Booking, Listing, Payment)
        .join(Listing, Listing.id == Booking.listing_id)
        .join(Payment, Payment.booking_id == Booking.id)
        .where(*where)
        .order_by(Booking.created_at.desc().nulls_last(), Booking.id.asc())
    )
    return [_to_out(b, lst, p) for b, lst, p in rows.all()]


async def list_driver_bookings(session: AsyncSession, driver_id: uuid.UUID) -> list[BookingOut]:
    """All the bookings of a driver, newest first."""
    return await _list_out(session, Booking.driver_id == driver_id)


async def list_listing_bookings(
    session: AsyncSession,
    host_id: uuid.UUID,
    listing_id: uuid.UUID,
    status: BookingStatus | None = None,
) -> list[BookingOut]:
    """The bookings of one listing, only for its host and optionally by status. 404 for an unknown
    listing and 403 for another host's listing.
    """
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
    session: AsyncSession,
    key: str,
    driver_id: uuid.UUID,
    quote_id: uuid.UUID,
    *,
    prefix: str,
) -> BookingOut | None:
    """Handle a repeated request (same idempotency key): return the booking that was already created,
    if there is one.

    The key is tied to the original driver, quote and booking type (instant or request). Using the
    same key for another quote or driver, or for the other booking type, gives a 409 error. Returns
    None if the key is new.
    """
    # Both modes must serialize the same key even when their quotes use different listings.
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"booking:{key}", 0)))
    )
    instant_key = f"{INSTANT_IDEMPOTENCY_PREFIX}{key}"
    request_key = f"{REQUEST_IDEMPOTENCY_PREFIX}{key}"
    keys = [instant_key, request_key]
    # Only instant bookings predate namespacing. A raw key using a reserved prefix
    # cannot be distinguished from another namespaced booking's stored key.
    legacy_key = not key.startswith((INSTANT_IDEMPOTENCY_PREFIX, REQUEST_IDEMPOTENCY_PREFIX))
    if legacy_key:
        keys.append(key)
    rows = await session.scalars(select(Booking).where(Booking.idempotency_key.in_(keys)))
    by_key = {booking.idempotency_key: booking for booking in rows}
    existing = by_key.get(f"{prefix}{key}")
    if existing is None and legacy_key and prefix == INSTANT_IDEMPOTENCY_PREFIX:
        existing = by_key.get(key)
    if existing is not None:
        if existing.driver_id != driver_id or existing.quote_id != quote_id:
            raise AppError(CONFLICT, "Idempotency key already used for a different request", 409)
        return await _booking_out(session, existing)
    if by_key:
        raise AppError(CONFLICT, "Idempotency key already used for a different booking mode", 409)
    return None


async def create_booking(
    session: AsyncSession, driver_id: uuid.UUID, quote_id: uuid.UUID, idempotency_key: str
) -> tuple[BookingOut, bool]:
    """Book a listing right away from a quote (instant booking). Returns (booking, created).

    `created` is False when this is a safe retry of an earlier request with the same key. This path
    works only in the dev environment; in production a booking needs host approval and real payment
    (403 otherwise).

    Steps: lock the driver and the listing, check the quote is the driver's and has not expired
    (410), check the listing is active and rentable, check an availability window still covers the
    time, check the driver has no overlapping booking and the listing is not already booked (409).
    Then save a CONFIRMED booking and a payment marked PAID by the "mock" provider, and commit. If
    any check fails, everything is rolled back.
    """
    if settings.ENV != "dev":
        raise AppError(FORBIDDEN, "Direct booking requires host approval and verified payment", 403)
    await _lock_driver_booking_changes(session, driver_id)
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

    replay = await _replay(
        session, idempotency_key, driver_id, quote_id, prefix=INSTANT_IDEMPOTENCY_PREFIX
    )
    if replay is not None:
        await session.rollback()  # release the listing lock
        return replay, False
    if quote.expires_at <= clock.utcnow():
        await session.rollback()
        raise AppError(EXPIRED, "Quote has expired", 410)
    if listing.state is not ListingState.ACTIVE or not is_rentable(
        listing.parking_right_type, listing.rental_eligibility
    ):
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
    window = covering_window(windows, quote.start_at, quote.end_at)
    if window is None or not package_interval_is_valid(
        window.package_type, quote.start_at, quote.end_at
    ):
        await session.rollback()
        raise AppError(
            NOT_AVAILABLE, "Requested time is no longer within the listing's availability", 422
        )
    if await _driver_has_overlap(session, driver_id, quote.start_at, quote.end_at):
        await session.rollback()
        raise AppError(CONFLICT, "Driver already has an overlapping reservation", 409)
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
        idempotency_key=f"{INSTANT_IDEMPOTENCY_PREFIX}{idempotency_key}",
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
    """Create a booking request that waits for the host's approval. Returns (booking, created).

    The booking is saved as PENDING and the payment as PENDING. The time is NOT reserved and nothing
    is charged yet. It uses the same checks as an instant booking about the quote, the listing and
    the availability window, but it does not check overlaps. Those are checked when the host
    approves. It needs the setting MARKETPLACE_REQUEST_BOOKING_ENABLED (403 if off), and a request
    whose start time has already passed is refused (410).
    """
    await _lock_driver_booking_changes(session, driver_id)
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
    replay = await _replay(
        session, idempotency_key, driver_id, quote_id, prefix=REQUEST_IDEMPOTENCY_PREFIX
    )
    if replay is not None:
        await session.rollback()
        return replay, False
    if not settings.MARKETPLACE_REQUEST_BOOKING_ENABLED:
        await session.rollback()
        raise AppError(FORBIDDEN, "Host-approved booking requests are disabled", 403)
    if quote.start_at <= clock.utcnow():
        await session.rollback()
        raise AppError(EXPIRED, "Booking request has expired", 410)
    if quote.expires_at <= clock.utcnow():
        await session.rollback()
        raise AppError(EXPIRED, "Quote has expired", 410)
    # A request that approval would always refuse is refused now.
    if listing.state is not ListingState.ACTIVE or not is_rentable(
        listing.parking_right_type, listing.rental_eligibility
    ):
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
    window = covering_window(windows, quote.start_at, quote.end_at)
    if window is None or not package_interval_is_valid(
        window.package_type, quote.start_at, quote.end_at
    ):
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
        idempotency_key=f"{REQUEST_IDEMPOTENCY_PREFIX}{idempotency_key}",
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
) -> tuple[Booking, Listing]:
    """Lock and return a booking and its listing for the host that owns them. The locks use the
    same order as booking creation, so concurrent changes cannot deadlock.
    """
    # Keep the same lock order as booking creation and availability edits.
    listing = await session.scalar(
        select(Listing)
        .join(Booking, Booking.listing_id == Listing.id)
        .where(Booking.id == booking_id, Listing.host_id == host_id)
        .with_for_update(of=Listing)
    )
    if listing is None:
        raise AppError(NOT_FOUND, "Booking request not found", 404)
    booking = await session.get(Booking, booking_id, with_for_update=True)
    if booking is None:
        raise AppError(NOT_FOUND, "Booking request not found", 404)
    return booking, listing


async def approve_booking_request(
    session: AsyncSession, host_id: uuid.UUID, booking_id: uuid.UUID
) -> BookingOut:
    """The host approves a pending request. Under row locks it checks that the request is still
    pending (an expired or already handled request is refused with 410 or 409), that the start
    time has not passed, that the listing is still active and rentable, that one availability
    window still covers the time, and that neither the driver nor the listing has an overlapping
    booking. Then it confirms the booking and records a simulated payment. Allowed only in the
    dev environment, because no real payment exists.
    """
    # This implementation records a simulated payment, not a verified provider charge.
    if settings.ENV != "dev":
        raise AppError(FORBIDDEN, "Booking confirmation requires verified payment", 403)
    driver_id = await session.scalar(select(Booking.driver_id).where(Booking.id == booking_id))
    if driver_id is None:
        raise AppError(NOT_FOUND, "Booking request not found", 404)
    await _lock_driver_booking_changes(session, driver_id)
    booking, listing = await _get_host_booking(session, host_id, booking_id)
    if booking.status is BookingStatus.EXPIRED:
        await session.rollback()
        raise AppError(EXPIRED, "Booking request has expired", 410)
    if booking.status is not BookingStatus.PENDING:
        current = booking.status.value
        await session.rollback()
        raise AppError(CONFLICT, f"Cannot approve a {current} request", 409)
    if booking.start_at <= clock.utcnow():
        booking.status = BookingStatus.EXPIRED
        payment = (
            await session.execute(select(Payment).where(Payment.booking_id == booking.id))
        ).scalar_one()
        payment.status = PaymentStatus.FAILED
        await session.commit()
        raise AppError(EXPIRED, "Booking request has expired", 410)
    if listing.state is not ListingState.ACTIVE or not is_rentable(
        listing.parking_right_type, listing.rental_eligibility
    ):
        await session.rollback()
        raise AppError(NOT_AVAILABLE, "Listing is no longer available for booking", 422)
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
    window = covering_window(windows, booking.start_at, booking.end_at)
    if window is None or not package_interval_is_valid(
        window.package_type, booking.start_at, booking.end_at
    ):
        await session.rollback()
        raise AppError(
            NOT_AVAILABLE, "Requested time is no longer within the listing's availability", 422
        )
    if await _driver_has_overlap(session, booking.driver_id, booking.start_at, booking.end_at):
        await session.rollback()
        raise AppError(CONFLICT, "Driver already has an overlapping reservation", 409)
    if (
        await session.execute(
            overlapping_bookings_stmt([booking.listing_id], booking.start_at, booking.end_at)
        )
    ).first():
        await session.rollback()
        raise AppError(CONFLICT, "Requested time is already booked", 409)
    try:
        booking.status = BookingStatus.CONFIRMED
        payment = (
            await session.execute(select(Payment).where(Payment.booking_id == booking.id))
        ).scalar_one()
        payment.status = PaymentStatus.PAID
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise_for_integrity_error(exc)
    return await _booking_out(session, booking)


async def decline_booking_request(
    session: AsyncSession, host_id: uuid.UUID, booking_id: uuid.UUID
) -> BookingOut:
    """The host declines a pending request and the payment is marked failed."""
    booking, _listing = await _get_host_booking(session, host_id, booking_id)
    if booking.status is not BookingStatus.PENDING:
        current = booking.status.value
        await session.rollback()
        raise AppError(CONFLICT, f"Cannot decline a {current} request", 409)
    booking.status = BookingStatus.DECLINED
    payment = (
        await session.execute(select(Payment).where(Payment.booking_id == booking.id))
    ).scalar_one()
    payment.status = PaymentStatus.FAILED
    await session.commit()
    return await _booking_out(session, booking)


async def expire_stale_requests(session: AsyncSession) -> int:
    """Expire pending booking requests whose start time has passed; return the count."""
    now = clock.utcnow()
    result = await session.execute(
        update(Booking)
        .where(Booking.status == BookingStatus.PENDING, Booking.start_at <= now)
        .values(status=BookingStatus.EXPIRED)
        .returning(Booking.id)
    )
    expired_ids = list(result.scalars().all())
    if expired_ids:
        await session.execute(
            update(Payment)
            .where(Payment.booking_id.in_(expired_ids), Payment.status == PaymentStatus.PENDING)
            .values(status=PaymentStatus.FAILED)
        )
        await session.commit()
    return len(expired_ids)


async def cancel_booking(
    session: AsyncSession, user_id: uuid.UUID, booking_id: uuid.UUID
) -> BookingOut:
    """The driver cancels a pending or confirmed booking. Locks the booking first, and a booking of
    another driver or in another status is refused (403, 409).
    """
    await _lock_driver_booking_changes(session, user_id)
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


async def create_slot_range_booking(
    session: AsyncSession, driver_id: uuid.UUID, body: SlotRangeBookingCreate
) -> tuple[SlotRangeBookingOut, bool]:
    """Book one day slot or night slot on every date of a range, all or nothing (dev environment only).

    If any date cannot be booked, none is booked. The dates must be 1-365 days and not in the past.
    Returns (group, created); `created` is False for a safe retry.
    """
    if settings.ENV != "dev":
        raise AppError(FORBIDDEN, "Direct booking requires host approval and verified payment", 403)
    slot = Slot(body.slot)
    try:
        dates = slot_dates(body.start_date, body.end_date)
    except ValueError as exc:
        raise AppError(VALIDATION, str(exc), 422) from exc
    if body.start_date < clock.utcnow().astimezone(JERUSALEM).date():
        raise AppError(VALIDATION, "start_date must not be in the past", 422)

    await _lock_driver_booking_changes(session, driver_id)
    listing = (
        await session.execute(
            select(Listing).where(Listing.id == body.listing_id).with_for_update()
        )
    ).scalar_one_or_none()
    if listing is None:
        raise AppError(NOT_FOUND, "Listing not found", 404)

    key_prefix = f"{INSTANT_IDEMPOTENCY_PREFIX}range:{body.idempotency_key}:"
    replay_group = await session.scalar(
        select(Booking.booking_group_id)
        .where(Booking.driver_id == driver_id, Booking.idempotency_key.startswith(key_prefix))
        .limit(1)
    )
    if replay_group is not None:
        await session.rollback()
        return await _slot_range_out(session, replay_group, body), False

    _, windows, listing_bookings = await load_listing_slots_context(
        session, listing.id, dates[0], dates[-1]
    )
    span_start, span_end = slot_bounds(dates[0], slot)[0], slot_bounds(dates[-1], slot)[1]
    driver_bookings = list(
        (
            await session.execute(
                select(Booking).where(
                    Booking.driver_id == driver_id,
                    Booking.status.in_(ACTIVE_BOOKING_STATUSES),
                    Booking.start_at < span_end,
                    Booking.end_at > span_start,
                )
            )
        )
        .scalars()
        .all()
    )
    prices: list[Decimal] = []
    for day in dates:
        info = slot_info(listing, windows, listing_bookings, day, slot)
        if info.state == "booked":
            await session.rollback()
            raise AppError(CONFLICT, f"{day.isoformat()} is already booked", 409)
        if info.state == "closed" or info.price is None:
            await session.rollback()
            raise AppError(NOT_AVAILABLE, f"{day.isoformat()} is not open for booking", 422)
        start_at, end_at = slot_bounds(day, slot)
        if any(b.start_at < end_at and b.end_at > start_at for b in driver_bookings):
            await session.rollback()
            raise AppError(CONFLICT, f"You already have a reservation on {day.isoformat()}", 409)
        prices.append(info.price)

    total = range_total(prices, monthly_price(windows))
    amounts = list(prices)
    amounts[-1] -= sum(prices, Decimal(0)) - total  # last slot absorbs any monthly discount
    group_id = uuid.uuid4()
    try:
        for day, amount in zip(dates, amounts, strict=True):
            start_at, end_at = slot_bounds(day, slot)
            booking = Booking(
                listing_id=listing.id,
                driver_id=driver_id,
                start_at=start_at,
                end_at=end_at,
                status=BookingStatus.CONFIRMED,
                idempotency_key=f"{key_prefix}{day.isoformat()}",
                booking_group_id=group_id,
            )
            session.add(booking)
            await session.flush()
            session.add(
                Payment(
                    booking_id=booking.id,
                    amount=amount,
                    status=PaymentStatus.PAID,
                    provider=PAYMENT_PROVIDER,
                )
            )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise_for_integrity_error(exc)
    return await _slot_range_out(session, group_id, body), True


async def _slot_range_out(
    session: AsyncSession, group_id: uuid.UUID, body: SlotRangeBookingCreate
) -> SlotRangeBookingOut:
    """Build the response of a range booking: its bookings sorted by date, their count and their
    total.
    """
    rows = sorted(
        await _list_out(session, Booking.booking_group_id == group_id), key=lambda b: b.start_at
    )
    return SlotRangeBookingOut(
        booking_group_id=group_id,
        listing_id=body.listing_id,
        slot=body.slot,
        start_date=body.start_date,
        end_date=body.end_date,
        nights_or_days=len(rows),
        total=sum((b.total for b in rows), Decimal(0)),
        bookings=rows,
    )
