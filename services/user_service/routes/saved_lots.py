from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.auth import get_current_user
from services.shared.database import get_session
from services.shared.models import User
from services.shared.schemas.user import SavedLotOut
from services.user_service.services import saved_lots as svc

router = APIRouter(prefix="/v1/saved-lots", tags=["saved-lots"])

LotId = Annotated[str, Path(min_length=1, max_length=200)]


@router.get("", response_model=list[SavedLotOut])
async def list_saved_lots(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[SavedLotOut]:
    return await svc.list_saved_lots(session, user)


@router.put("/{lot_id}", response_model=SavedLotOut)
async def save_lot(
    lot_id: LotId,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SavedLotOut:
    return await svc.save_lot(session, user, lot_id)


@router.delete("/{lot_id}", status_code=204)
async def remove_saved_lot(
    lot_id: LotId,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    await svc.remove_saved_lot(session, user, lot_id)
    return Response(status_code=204)
