import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services import clock
from services.marketplace_service.services.listing_images import image_out
from services.marketplace_service.services.quotes import (
    covering_window,
    overlapping_bookings_stmt,
    package_interval_is_valid,
    price_for,
)
from services.shared.config import settings
from services.shared.errors import FORBIDDEN, NOT_FOUND, AppError
from services.shared.geo import EARTH_RADIUS_M, haversine_m
from services.shared.models import (
    AvailabilityWindow,
    Booking,
    BookingStatus,
    Listing,
    ListingImage,
    ListingState,
    PackageType,
)
from services.shared.schemas.listing import (
    AvailabilityWindowCreate,
    AvailabilityWindowOut,
    ListingCreate,
    ListingOut,
    ListingSearchItem,
    ListingUpdate,
)

LISTING_NOT_ELIGIBLE = "LISTING_NOT_ELIGIBLE"
BLOCKED_PARKING_RIGHTS = {"shared", "restricted"}
ELIGIBLE_RENTAL = "permitted"
METERS_PER_DEGREE = EARTH_RADIUS_M * 3.141592653589793 / 180


def is_rentable(parking_right_type: str | None, rental_eligibility: str | None) -> bool:
    """Return True if the parking may be rented out: the parking right type is not "shared" or
    "restricted", and the rental eligibility is "permitted". In other words: own parking with
    permitted rental.
    """
    return (
        parking_right_type not in BLOCKED_PARKING_RIGHTS and rental_eligibility == ELIGIBLE_RENTAL
    )


def _windows(
    listing_id: uuid.UUID, items: list[AvailabilityWindowCreate]
) -> list[AvailabilityWindow]:
    """Convert the availability window requests to database records of the listing."""
    return [
        AvailabilityWindow(
            listing_id=listing_id,
            start_at=w.start_at,
            end_at=w.end_at,
            package_type=w.package_type,
            price=w.price,
        )
        for w in items
    ]


def _ensure_non_overlapping_windows(items: list[AvailabilityWindowCreate]) -> None:
    """Reject windows of the same package type that overlap each other (422)."""
    ordered = sorted(items, key=lambda item: (item.package_type.value, item.start_at))
    previous: dict[PackageType, AvailabilityWindowCreate] = {}
    for item in ordered:
        prior = previous.get(item.package_type)
        if prior is not None and item.start_at < prior.end_at:
            raise AppError(
                "VALIDATION", "Availability windows of the same rental type cannot overlap", 422
            )
        previous[item.package_type] = item


async def _out(session: AsyncSession, listing: Listing) -> ListingOut:
    """Build the listing response with its availability windows."""
    windows = (
        (
            await session.execute(
                select(AvailabilityWindow)
                .where(AvailabilityWindow.listing_id == listing.id)
                .order_by(AvailabilityWindow.start_at)
            )
        )
        .scalars()
        .all()
    )
    return ListingOut(
        id=listing.id,
        host_id=listing.host_id,
        lat=listing.lat,
        lon=listing.lon,
        city=listing.city,
        access_type=listing.access_type,
        state=listing.state,
        vehicle_limits=listing.vehicle_limits,
        parking_right_type=listing.parking_right_type,
        rental_eligibility=listing.rental_eligibility,
        listing_metadata=listing.listing_metadata,
        availability_windows=[AvailabilityWindowOut.model_validate(w) for w in windows],
    )


async def create_listing(
    session: AsyncSession, host_id: uuid.UUID, data: ListingCreate, *, draft: bool = True
) -> ListingOut:
    """Create a listing for a host, as a draft or published. A published listing is allowed only in
    the dev environment and only for an eligible parking right.
    """
    if not draft and settings.ENV != "dev":
        raise AppError(FORBIDDEN, "Public listing creation requires verification and review", 403)
    if not draft and (
        data.parking_right_type in BLOCKED_PARKING_RIGHTS
        or data.rental_eligibility != ELIGIBLE_RENTAL
    ):
        raise AppError(
            LISTING_NOT_ELIGIBLE,
            "Only parking you own with permitted rental eligibility can be listed",
            422,
        )
    listing = Listing(
        host_id=host_id,
        lat=data.lat,
        lon=data.lon,
        city=data.city,
        access_type=data.access_type,
        vehicle_limits=data.vehicle_limits,
        parking_right_type=data.parking_right_type,
        rental_eligibility=data.rental_eligibility,
        listing_metadata=data.listing_metadata,
        state=ListingState.DRAFT if draft else ListingState.ACTIVE,
    )
    session.add(listing)
    await session.flush()
    session.add_all(_windows(listing.id, data.availability_windows))
    await session.commit()
    return await _out(session, listing)


async def get_listing(
    session: AsyncSession, listing_id: uuid.UUID, user_id: uuid.UUID
) -> ListingOut:
    """Return a listing; a draft is visible only to its host (otherwise 404)."""
    listing = await session.get(Listing, listing_id)
    if listing is None:
        raise AppError(NOT_FOUND, "Listing not found", 404)
    if listing.state is ListingState.DRAFT and listing.host_id != user_id:
        raise AppError(NOT_FOUND, "Listing not found", 404)
    return await _out(session, listing)


async def list_mine(session: AsyncSession, host_id: uuid.UUID) -> list[ListingOut]:
    """All the listings of a host."""
    rows = (
        (await session.execute(select(Listing).where(Listing.host_id == host_id))).scalars().all()
    )
    return [await _out(session, row) for row in rows]


async def list_demo_inventory(session: AsyncSession) -> list[ListingOut]:
    """The listings marked as demo, ordered by their demo id."""
    rows = (
        (
            await session.execute(
                select(Listing)
                .where(Listing.listing_metadata["demo"].as_boolean().is_(True))
                .order_by(Listing.listing_metadata["demo_listing_id"].as_string())
            )
        )
        .scalars()
        .all()
    )
    return [await _out(session, row) for row in rows]


async def update_listing(
    session: AsyncSession, host_id: uuid.UUID, listing_id: uuid.UUID, data: ListingUpdate
) -> ListingOut:
    """Update a listing under a row lock, including its availability windows (validated not to
    overlap).
    """
    listing = (
        await session.execute(select(Listing).where(Listing.id == listing_id).with_for_update())
    ).scalar_one_or_none()
    if listing is None:
        raise AppError(NOT_FOUND, "Listing not found", 404)
    if listing.host_id != host_id:
        raise AppError(FORBIDDEN, "Not your listing", 403)
    if data.state is not None and (
        (listing.state is ListingState.DRAFT and data.state is not ListingState.DRAFT)
        or (listing.state is not ListingState.DRAFT and data.state is ListingState.DRAFT)
    ):
        raise AppError(FORBIDDEN, "Draft publication requires verification and review", 403)
    if data.access_type is not None:
        listing.access_type = data.access_type
    if data.lat is not None:
        listing.lat = data.lat
    if data.lon is not None:
        listing.lon = data.lon
    if data.city is not None:
        listing.city = data.city
    if data.state is not None:
        listing.state = data.state
    if data.parking_right_type is not None:
        listing.parking_right_type = data.parking_right_type
    if data.rental_eligibility is not None:
        listing.rental_eligibility = data.rental_eligibility
    if "access_instructions" in data.model_fields_set:
        listing.access_instructions = data.access_instructions
    if "vehicle_limits" in data.model_fields_set:
        listing.vehicle_limits = data.vehicle_limits
    if "listing_metadata" in data.model_fields_set:
        listing.listing_metadata = data.listing_metadata
    if data.availability_windows is not None:
        proposed = data.availability_windows
        _ensure_non_overlapping_windows(proposed)
        reservations = (
            await session.execute(
                select(Booking)
                .where(
                    Booking.listing_id == listing_id,
                    Booking.status.in_(
                        (BookingStatus.HELD, BookingStatus.CONFIRMED, BookingStatus.IN_USE)
                    ),
                    Booking.end_at > clock.utcnow(),
                )
                .with_for_update()
            )
        ).scalars()
        if any(
            covering_window(proposed, booking.start_at, booking.end_at) is None
            for booking in reservations
        ):
            await session.rollback()
            raise AppError(
                "AVAILABILITY_CONFLICT",
                "Availability changes must preserve confirmed reservations",
                409,
            )
        old = await session.execute(
            select(AvailabilityWindow).where(AvailabilityWindow.listing_id == listing_id)
        )
        for window in old.scalars():
            await session.delete(window)
        session.add_all(_windows(listing_id, data.availability_windows))
    await session.commit()
    return await _out(session, listing)


async def search_listings(
    session: AsyncSession,
    *,
    lat: float,
    lon: float,
    radius_m: int,
    start_at: datetime,
    end_at: datetime,
    max_price: Decimal | None,
    city: str,
) -> list[ListingSearchItem]:
    """Find active, eligible listings near a point: a cheap latitude filter in SQL, then the exact
    distance. A listing is kept only if one availability window covers the whole time range and
    no booking overlaps; the price comes from that window, and an optional maximum price is
    applied. Returns them with their images.
    """
    # Cheap latitude prefilter in SQL; exact haversine in Python.
    dlat = radius_m / METERS_PER_DEGREE
    listings = (
        (
            await session.execute(
                select(Listing).where(
                    Listing.city == city,
                    Listing.state == ListingState.ACTIVE,
                    Listing.parking_right_type.not_in(BLOCKED_PARKING_RIGHTS),
                    Listing.rental_eligibility == ELIGIBLE_RENTAL,
                    Listing.lat.between(lat - dlat, lat + dlat),
                )
            )
        )
        .scalars()
        .all()
    )
    nearby = [
        (listing, distance)
        for listing in listings
        if (distance := haversine_m(lat, lon, listing.lat, listing.lon)) <= radius_m
    ]
    if not nearby:
        return []
    ids = [listing.id for listing, _ in nearby]
    windows = (
        (
            await session.execute(
                select(AvailabilityWindow).where(AvailabilityWindow.listing_id.in_(ids))
            )
        )
        .scalars()
        .all()
    )
    booked = {
        b.listing_id
        for b in (await session.execute(overlapping_bookings_stmt(ids, start_at, end_at)))
        .scalars()
        .all()
    }
    image_rows = (
        await session.scalars(
            select(ListingImage)
            .where(ListingImage.listing_id.in_(ids))
            .order_by(ListingImage.listing_id, ListingImage.position)
        )
    ).all()
    images_by_listing: dict[uuid.UUID, list[ListingImage]] = {}
    for image in image_rows:
        images_by_listing.setdefault(image.listing_id, []).append(image)
    items: list[ListingSearchItem] = []
    for listing, distance in nearby:
        if listing.id in booked:
            continue
        window = covering_window(
            [w for w in windows if w.listing_id == listing.id], start_at, end_at
        )
        if window is None or not package_interval_is_valid(window.package_type, start_at, end_at):
            continue
        total = price_for(window, start_at, end_at)
        if max_price is not None and total > max_price:
            continue
        items.append(
            ListingSearchItem(
                id=listing.id,
                lat=listing.lat,
                lon=listing.lon,
                city=listing.city,
                access_type=listing.access_type,
                package_type=PackageType(window.package_type),
                distance_m=round(distance, 1),
                total=total,
                listing_metadata=listing.listing_metadata,
                images=[image_out(image) for image in images_by_listing.get(listing.id, [])],
            )
        )
    return sorted(items, key=lambda i: i.distance_m)
