import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services import bookings as booking_svc
from services.marketplace_service.services import listings as svc
from services.shared.auth import get_current_user, require_role
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.errors import VALIDATION, AppError
from services.shared.models import BookingStatus, User
from services.shared.models.user import DEFAULT_CITY
from services.shared.schemas.booking import BookingOut
from services.shared.schemas.listing import (
    ListingCreate,
    ListingOut,
    ListingSearchItem,
    ListingUpdate,
)

router = APIRouter(prefix="/v1/listings", tags=["listings"])
require_host = require_role("host")


@router.post("", response_model=ListingOut, status_code=201)
async def create_listing(
    body: ListingCreate,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> ListingOut:
    if settings.ENV != "dev":
        raise AppError("PUBLICATION_REVIEW_REQUIRED", "Use the draft listing workflow", 403)
    return await svc.create_listing(session, host.id, body, draft=False)


@router.post("/drafts", response_model=ListingOut, status_code=201)
async def create_draft(
    body: ListingCreate,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> ListingOut:
    return await svc.create_listing(session, host.id, body, draft=True)


# Static paths are declared before "/{listing_id}" so they are not parsed as ids.
@router.get("/mine", response_model=list[ListingOut])
async def my_listings(
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> list[ListingOut]:
    return await svc.list_mine(session, host.id)


@router.get("/demo-inventory", response_model=list[ListingOut])
async def demo_inventory(
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ListingOut]:
    if settings.ENV != "dev":
        raise AppError("NOT_FOUND", "Not Found", 404)
    return await svc.list_demo_inventory(session)


@router.get("/search", response_model=list[ListingSearchItem])
async def search(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    start_at: AwareDatetime = Query(),
    end_at: AwareDatetime = Query(),
    radius_m: int = Query(default=1000, ge=1, le=5000),
    max_price: Decimal | None = Query(default=None, ge=0),
    city: str = DEFAULT_CITY,
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ListingSearchItem]:
    if end_at <= start_at:
        raise AppError(VALIDATION, "end_at must be after start_at", 422)
    return await svc.search_listings(
        session,
        lat=lat,
        lon=lon,
        radius_m=radius_m,
        start_at=start_at,
        end_at=end_at,
        max_price=max_price,
        city=city,
    )


@router.get("/{listing_id}", response_model=ListingOut)
async def get_listing(
    listing_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ListingOut:
    return await svc.get_listing(session, listing_id, user.id)


@router.get("/{listing_id}/bookings", response_model=list[BookingOut])
async def listing_bookings(
    listing_id: uuid.UUID,
    status: BookingStatus | None = Query(default=None),
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> list[BookingOut]:
    return await booking_svc.list_listing_bookings(session, host.id, listing_id, status)


@router.put("/{listing_id}", response_model=ListingOut)
async def update_listing(
    listing_id: uuid.UUID,
    body: ListingUpdate,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> ListingOut:
    return await svc.update_listing(session, host.id, listing_id, body)
