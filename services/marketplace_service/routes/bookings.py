import hmac
import uuid

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services import bookings as booking_svc
from services.marketplace_service.services import quotes as quote_svc
from services.shared.auth import get_current_user, require_role
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.errors import FORBIDDEN, NOT_FOUND, AppError
from services.shared.models import Quote, User
from services.shared.schemas.booking import (
    BookingCreate,
    BookingOut,
    BookingRequestCreate,
    QuoteCreate,
    QuoteOut,
    SlotRangeBookingCreate,
    SlotRangeBookingOut,
)

quotes_router = APIRouter(prefix="/v1/quotes", tags=["quotes"])
router = APIRouter(prefix="/v1/bookings", tags=["bookings"])
require_host = require_role("host")


def _quote_out(quote: Quote) -> QuoteOut:
    """Convert a quote to the response."""
    return QuoteOut(
        id=quote.id,
        listing_id=quote.listing_id,
        start_at=quote.start_at,
        end_at=quote.end_at,
        total=quote.total,
        expires_at=quote.expires_at,
    )


@quotes_router.post("", response_model=QuoteOut, status_code=201)
async def create_quote(
    body: QuoteCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> QuoteOut:
    """Create a price quote for a listing and a time range for the signed-in driver."""
    quote = await quote_svc.create_quote(
        session, user.id, body.listing_id, body.start_at, body.end_at
    )
    return _quote_out(quote)


@quotes_router.get("/{quote_id}", response_model=QuoteOut)
async def get_quote(
    quote_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> QuoteOut:
    """Return a quote by id. Only the driver who asked for it may read it."""
    quote = await session.get(Quote, quote_id)
    if quote is None:
        raise AppError(NOT_FOUND, "Quote not found", 404)
    if quote.driver_id != user.id:
        raise AppError(FORBIDDEN, "Not your quote", 403)
    return _quote_out(quote)


@router.post("", response_model=BookingOut, status_code=201)
async def create_booking(
    body: BookingCreate,
    response: Response,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> BookingOut:
    """201 for a new booking; 200 when an idempotent retry returns the existing one."""
    booking, created = await booking_svc.create_booking(
        session, user.id, body.quote_id, body.idempotency_key
    )
    if not created:
        response.status_code = 200
    return booking


@router.post("/slot-range", response_model=SlotRangeBookingOut, status_code=201)
async def create_slot_range_booking(
    body: SlotRangeBookingCreate,
    response: Response,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SlotRangeBookingOut:
    """Book a day or night slot on every date of a range: 201 new, 200 idempotent replay."""
    group, created = await booking_svc.create_slot_range_booking(session, user.id, body)
    if not created:
        response.status_code = 200
    return group


@router.post("/requests", response_model=BookingOut, status_code=201)
async def create_booking_request(
    body: BookingRequestCreate,
    response: Response,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> BookingOut:
    """Ask the host to approve a booking from a quote. A retry with the same key returns the same
    request (status 200 instead of 201).
    """
    booking, created = await booking_svc.create_booking_request(
        session, user.id, body.quote_id, body.idempotency_key
    )
    if not created:
        response.status_code = 200
    return booking


@router.post("/{booking_id}/approve", response_model=BookingOut)
async def approve_booking_request(
    booking_id: uuid.UUID,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> BookingOut:
    """The host approves a pending booking request."""
    return await booking_svc.approve_booking_request(session, host.id, booking_id)


@router.post("/{booking_id}/decline", response_model=BookingOut)
async def decline_booking_request(
    booking_id: uuid.UUID,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> BookingOut:
    """The host declines a pending booking request."""
    return await booking_svc.decline_booking_request(session, host.id, booking_id)


@router.get("/mine", response_model=list[BookingOut])
async def my_bookings(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[BookingOut]:
    """List the signed-in driver's bookings."""
    return await booking_svc.list_driver_bookings(session, user.id)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
async def cancel_booking(
    booking_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> BookingOut:
    """Cancel a booking of the signed-in driver."""
    return await booking_svc.cancel_booking(session, user.id, booking_id)


def _require_internal_key(x_internal_key: str | None = Header(default=None)) -> None:
    """Allow the request only with the correct internal service key (compared in constant time);
    otherwise 401.
    """
    expected = settings.INTERNAL_API_KEY
    if (
        not expected
        or not x_internal_key
        or not hmac.compare_digest(x_internal_key.encode(), expected.encode())
    ):
        raise AppError("UNAUTHORIZED", "Invalid or missing internal key", 401)


@router.post("/expire-stale", dependencies=[Depends(_require_internal_key)])
async def expire_stale_requests(
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    """Internal endpoint that expires the pending requests whose start time has passed, and returns
    how many.
    """
    count = await booking_svc.expire_stale_requests(session)
    return {"expired": count}
