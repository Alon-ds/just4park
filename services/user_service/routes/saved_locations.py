import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.auth import get_current_user
from services.shared.database import get_session
from services.shared.models import User
from services.shared.schemas.user import SavedLocationCreate, SavedLocationOut
from services.user_service.services import saved_locations as svc

router = APIRouter(prefix="/v1/saved-locations", tags=["saved-locations"])


@router.get("", response_model=list[SavedLocationOut])
async def list_saved_locations(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[SavedLocationOut]:
    """List the signed-in user's saved locations."""
    return [svc.to_out(loc) for loc in await svc.list_saved_locations(session, user)]


@router.post("", response_model=SavedLocationOut, status_code=201)
async def create_saved_location(
    data: SavedLocationCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SavedLocationOut:
    """Save a location for the user. Saving a home or work location that already exists updates
    that one in place.
    """
    return svc.to_out(await svc.upsert_saved_location(session, user, data))


@router.put("/{location_id}", response_model=SavedLocationOut)
async def update_saved_location(
    location_id: uuid.UUID,
    data: SavedLocationCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SavedLocationOut:
    """Update the name, address and position of one of the user's saved locations."""
    return svc.to_out(await svc.update_saved_location(session, user, location_id, data))


@router.delete("/{location_id}", status_code=204)
async def delete_saved_location(
    location_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Delete one of the user's saved locations (204)."""
    await svc.delete_saved_location(session, user, location_id)
    return Response(status_code=204)
