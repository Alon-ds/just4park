import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response
from pydantic import AwareDatetime, BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services import bookings as booking_svc
from services.marketplace_service.services import calendar as calendar_svc
from services.marketplace_service.services import listing_images as images_svc
from services.marketplace_service.services import listings as svc
from services.marketplace_service.services import media_storage
from services.shared.auth import get_current_user, get_optional_current_user, require_role
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.errors import VALIDATION, AppError
from services.shared.models import BookingStatus, Listing, ListingState, User
from services.shared.models.user import DEFAULT_CITY
from services.shared.schemas.booking import BookingOut
from services.shared.schemas.listing import (
    ListingCalendarOut,
    ListingCreate,
    ListingHostDetailsOut,
    ListingImageOut,
    ListingOut,
    ListingSearchItem,
    ListingUpdate,
)

router = APIRouter(prefix="/v1/listings", tags=["listings"])
require_host = require_role("host")


class ListingImageOrder(BaseModel):
    """Request body with the image ids in their new order."""

    image_ids: list[uuid.UUID]


@router.post("", response_model=ListingOut, status_code=201)
async def create_listing(
    body: ListingCreate,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> ListingOut:
    """Create a listing that is published at once. Allowed only in the dev environment; in
    production the draft workflow with review is required.
    """
    if settings.ENV != "dev":
        raise AppError("PUBLICATION_REVIEW_REQUIRED", "Use the draft listing workflow", 403)
    return await svc.create_listing(session, host.id, body, draft=False)


@router.post("/drafts", response_model=ListingOut, status_code=201)
async def create_draft(
    body: ListingCreate,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> ListingOut:
    """Create a draft listing for the host."""
    return await svc.create_listing(session, host.id, body, draft=True)


# Static paths are declared before "/{listing_id}" so they are not parsed as ids.
@router.get("/mine", response_model=list[ListingOut])
async def my_listings(
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> list[ListingOut]:
    """List the host's listings."""
    return await svc.list_mine(session, host.id)


@router.get("/demo-inventory", response_model=list[ListingOut])
async def demo_inventory(
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ListingOut]:
    """List the demo listings (dev environment only)."""
    if settings.ENV != "dev":
        raise AppError("NOT_FOUND", "Not Found", 404)
    return await svc.list_demo_inventory(session)


@router.get("/{listing_id}/images", response_model=list[ListingImageOut])
async def list_listing_images(
    listing_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ListingImageOut]:
    """List a listing's images, if the user may see the listing."""
    await images_svc.get_accessible_listing(session, listing_id, user.id)
    return [
        images_svc.image_out(image) for image in await images_svc.list_images(session, listing_id)
    ]


@router.post("/{listing_id}/images", response_model=ListingImageOut, status_code=201)
async def upload_listing_image(
    listing_id: uuid.UUID,
    file: UploadFile = File(),
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> ListingImageOut:
    """Upload an image (up to the maximum size) to the host's listing."""
    data = await file.read(media_storage.MAX_IMAGE_BYTES + 1)
    if len(data) > media_storage.MAX_IMAGE_BYTES:
        raise AppError("VALIDATION", "Image exceeds the 10 MiB limit", 413)
    image = await images_svc.upload(session, listing_id, host.id, file.content_type or "", data)
    return images_svc.image_out(image)


@router.put("/{listing_id}/images/order", response_model=list[ListingImageOut])
async def reorder_listing_images(
    listing_id: uuid.UUID,
    body: ListingImageOrder,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> list[ListingImageOut]:
    """Set the order of the listing's images."""
    ordered = await images_svc.reorder(session, listing_id, body.image_ids, host.id)
    return [images_svc.image_out(image) for image in ordered]


@router.put("/{listing_id}/images/{image_id}/cover", response_model=ListingImageOut)
async def set_listing_cover(
    listing_id: uuid.UUID,
    image_id: uuid.UUID,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> ListingImageOut:
    """Make the image the listing's cover."""
    return images_svc.image_out(await images_svc.set_cover(session, listing_id, image_id, host.id))


@router.delete("/{listing_id}/images/{image_id}", status_code=204)
async def delete_listing_image(
    listing_id: uuid.UUID,
    image_id: uuid.UUID,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Delete an image of the listing (204)."""
    await images_svc.remove(session, listing_id, image_id, host.id)
    return Response(status_code=204)


@router.get("/{listing_id}/images/{image_id}/content")
async def get_listing_image_content(
    listing_id: uuid.UUID,
    image_id: uuid.UUID,
    user: User | None = Depends(get_optional_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Return the image file. A draft listing's image is visible only to its host. The response is
    marked private and not to be sniffed.
    """
    listing = await session.get(Listing, listing_id)
    if listing is None or (
        listing.state is ListingState.DRAFT and (user is None or listing.host_id != user.id)
    ):
        raise AppError("NOT_FOUND", "Listing not found", 404)
    image = await images_svc.get_image(session, image_id)
    if image.listing_id != listing_id:
        raise AppError("NOT_FOUND", "Image not found", 404)
    return Response(
        content=media_storage.read(image.storage_key),
        media_type=image.content_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=300"},
    )


@router.get("/{listing_id}/host-details", response_model=ListingHostDetailsOut)
async def host_listing_details(
    listing_id: uuid.UUID,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> ListingHostDetailsOut:
    """The listing with the details that only its host may see."""
    listing = await images_svc.owned_listing(session, listing_id, host.id)
    listing_out = await svc.get_listing(session, listing_id, host.id)
    return ListingHostDetailsOut(
        **listing_out.model_dump(), access_instructions=listing.access_instructions
    )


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
    """Search private listings near a point for a time range, available (not booked) in it, with an
    optional maximum price.
    """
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
    """Return one listing (a draft only to its host)."""
    return await svc.get_listing(session, listing_id, user.id)


@router.get("/{listing_id}/calendar", response_model=ListingCalendarOut)
async def listing_calendar(
    listing_id: uuid.UUID,
    start: date = Query(alias="from"),
    end: date = Query(alias="to"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ListingCalendarOut:
    """Day/night slot states for drivers: free, booked or closed. No booking details."""
    return await calendar_svc.listing_calendar(session, listing_id, start, end)


@router.get("/{listing_id}/bookings", response_model=list[BookingOut])
async def listing_bookings(
    listing_id: uuid.UUID,
    status: BookingStatus | None = Query(default=None),
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> list[BookingOut]:
    """List the bookings of a listing, only for its host, optionally by status."""
    return await booking_svc.list_listing_bookings(session, host.id, listing_id, status)


@router.put("/{listing_id}", response_model=ListingOut)
async def update_listing(
    listing_id: uuid.UUID,
    body: ListingUpdate,
    host: User = Depends(require_host),
    session: AsyncSession = Depends(get_session),
) -> ListingOut:
    """Update a listing's fields or availability windows (host only)."""
    return await svc.update_listing(session, host.id, listing_id, body)
