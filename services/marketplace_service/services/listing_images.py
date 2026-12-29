"""Persistence and access rules for host supplied listing photographs."""

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services import media_storage
from services.shared.errors import FORBIDDEN, NOT_FOUND, AppError
from services.shared.models import Listing, ListingImage, ListingState
from services.shared.schemas.listing import ListingImageOut


def image_out(image: ListingImage) -> ListingImageOut:
    """Convert an image record to the response."""
    return ListingImageOut(
        id=image.id,
        listing_id=image.listing_id,
        content_type=image.content_type,
        size_bytes=image.size_bytes,
        position=image.position,
        is_cover=image.is_cover,
        url=f"/v1/listings/{image.listing_id}/images/{image.id}/content",
    )


async def owned_listing(
    session: AsyncSession, listing_id: uuid.UUID, host_id: uuid.UUID
) -> Listing:
    """The listing, only if it belongs to the host: 404 for an unknown listing and 403 for another
    host's.
    """
    listing = await session.get(Listing, listing_id)
    if listing is None:
        raise AppError(NOT_FOUND, "Listing not found", 404)
    if listing.host_id != host_id:
        raise AppError(FORBIDDEN, "Not your listing", 403)
    return listing


async def list_images(session: AsyncSession, listing_id: uuid.UUID) -> list[ListingImage]:
    """A listing's images in display order."""
    return list(
        (
            await session.scalars(
                select(ListingImage)
                .where(ListingImage.listing_id == listing_id)
                .order_by(ListingImage.position, ListingImage.id)
            )
        ).all()
    )


async def upload(
    session: AsyncSession,
    listing_id: uuid.UUID,
    host_id: uuid.UUID,
    content_type: str,
    data: bytes,
) -> ListingImage:
    """Check the file is a valid image, save the file and add it to the listing at the end of the
    order; the first image becomes the cover. If the database save fails the file is deleted
    again. Only the host may do it.
    """
    listing = await owned_listing(session, listing_id, host_id)
    extension = media_storage.validate_image(content_type, data)
    images = await list_images(session, listing_id)
    key = media_storage.new_storage_key(extension)
    media_storage.write(key, data)
    image = ListingImage(
        listing_id=listing.id,
        storage_key=key,
        content_type=content_type,
        size_bytes=len(data),
        position=len(images),
        is_cover=not images,
    )
    try:
        session.add(image)
        await session.commit()
        await session.refresh(image)
    except Exception:
        await session.rollback()
        media_storage.remove(key)
        raise
    return image


async def get_accessible_listing(
    session: AsyncSession, listing_id: uuid.UUID, user_id: uuid.UUID
) -> Listing:
    """The listing if the user may see it; a draft is visible only to its host (otherwise 404)."""
    listing = await session.get(Listing, listing_id)
    if listing is None or (listing.state is ListingState.DRAFT and listing.host_id != user_id):
        raise AppError(NOT_FOUND, "Listing not found", 404)
    return listing


async def get_image(session: AsyncSession, image_id: uuid.UUID) -> ListingImage:
    """An image record by id, or 404."""
    image = await session.get(ListingImage, image_id)
    if image is None:
        raise AppError(NOT_FOUND, "Image not found", 404)
    return image


async def set_cover(
    session: AsyncSession, listing_id: uuid.UUID, image_id: uuid.UUID, host_id: uuid.UUID
) -> ListingImage:
    """Make one image the cover and the others not, under a lock on the listing."""
    await owned_listing(session, listing_id, host_id)
    await session.execute(select(Listing).where(Listing.id == listing_id).with_for_update())
    images = await list_images(session, listing_id)
    target = next((item for item in images if item.id == image_id), None)
    if target is None:
        raise AppError(NOT_FOUND, "Image not found", 404)
    await session.execute(
        update(ListingImage)
        .where(ListingImage.listing_id == listing_id, ListingImage.is_cover.is_(True))
        .values(is_cover=False)
    )
    await session.flush()
    target.is_cover = True
    await session.commit()
    await session.refresh(target)
    return target


async def reorder(
    session: AsyncSession, listing_id: uuid.UUID, ordered_ids: list[uuid.UUID], host_id: uuid.UUID
) -> list[ListingImage]:
    """Apply a new order of all the listing's images (the list must contain exactly the same
    images), under a lock on the listing.
    """
    await owned_listing(session, listing_id, host_id)
    await session.execute(select(Listing).where(Listing.id == listing_id).with_for_update())
    images = await list_images(session, listing_id)
    by_id = {item.id: item for item in images}
    if len(ordered_ids) != len(images) or set(ordered_ids) != set(by_id):
        raise AppError("VALIDATION", "Order must contain each image exactly once", 422)
    for index, image_id in enumerate(ordered_ids):
        by_id[image_id].position = -(index + 1)
    await session.flush()
    for index, image_id in enumerate(ordered_ids):
        by_id[image_id].position = index
    await session.commit()
    return [by_id[image_id] for image_id in ordered_ids]


async def remove(
    session: AsyncSession, listing_id: uuid.UUID, image_id: uuid.UUID, host_id: uuid.UUID
) -> str:
    """Delete an image under a lock on the listing: the remaining images are renumbered, the first
    one becomes the cover if the cover was deleted, and then the file is deleted.
    """
    await owned_listing(session, listing_id, host_id)
    await session.execute(select(Listing).where(Listing.id == listing_id).with_for_update())
    images = await list_images(session, listing_id)
    target = next((item for item in images if item.id == image_id), None)
    if target is None:
        raise AppError(NOT_FOUND, "Image not found", 404)
    key = target.storage_key
    remaining = [item for item in images if item.id != image_id]
    was_cover = target.is_cover
    await session.delete(target)
    for index, item in enumerate(remaining):
        item.position = -(index + 1)
        if was_cover:
            item.is_cover = False
    await session.flush()
    for index, item in enumerate(remaining):
        item.position = index
    if was_cover and remaining:
        remaining[0].is_cover = True
    await session.commit()
    media_storage.remove(key)
    return key
