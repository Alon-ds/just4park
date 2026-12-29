import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.auth import get_current_user
from services.shared.database import get_session
from services.shared.models import User
from services.shared.schemas.user import RoutineCreate, RoutineOut
from services.user_service.services import routines as svc

router = APIRouter(prefix="/v1/routines", tags=["routines"])


@router.get("", response_model=list[RoutineOut])
async def list_routines(
    user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> list[RoutineOut]:
    """List the signed-in user's routines."""
    return [svc.to_out(r) for r in await svc.list_routines(session, user)]


@router.post("", response_model=RoutineOut, status_code=201)
async def create_routine(
    data: RoutineCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> RoutineOut:
    """Create a routine for the signed-in user."""
    return svc.to_out(await svc.create_routine(session, user, data))


@router.put("/{routine_id}", response_model=RoutineOut)
async def update_routine(
    routine_id: uuid.UUID,
    data: RoutineCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> RoutineOut:
    """Replace the fields of one of the user's routines."""
    return svc.to_out(await svc.update_routine(session, user, routine_id, data))


@router.delete("/{routine_id}", status_code=204)
async def delete_routine(
    routine_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Delete one of the user's routines (204)."""
    await svc.delete_routine(session, user, routine_id)
    return Response(status_code=204)
