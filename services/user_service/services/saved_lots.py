from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.errors import NOT_FOUND, AppError
from services.shared.models import PublicLot, SavedLot, User
from services.shared.schemas.user import SavedLotOut

MAX_SAVED_LOTS = 100
SAVED_LOT_LIMIT = "SAVED_LOT_LIMIT"


def _out(saved: SavedLot, lot: PublicLot) -> SavedLotOut:
    return SavedLotOut(
        lot_id=lot.id,
        name=lot.name,
        lat=lot.lat,
        lon=lot.lon,
        address=lot.address,
        city=lot.city,
        saved_at=saved.created_at,
    )


async def list_saved_lots(session: AsyncSession, user: User) -> list[SavedLotOut]:
    rows = await session.execute(
        select(SavedLot, PublicLot)
        .join(PublicLot, PublicLot.id == SavedLot.lot_id)
        .where(SavedLot.user_id == user.id)
        .order_by(SavedLot.created_at.desc(), PublicLot.id)
    )
    return [_out(saved, lot) for saved, lot in rows.all()]


async def save_lot(session: AsyncSession, user: User, lot_id: str) -> SavedLotOut:
    """Idempotent: saving a lot that is already saved changes nothing."""
    lot = await session.get(PublicLot, lot_id)
    if lot is None:
        raise AppError(NOT_FOUND, "Lot not found", 404)
    existing = (
        await session.execute(
            select(SavedLot).where(SavedLot.user_id == user.id, SavedLot.lot_id == lot_id)
        )
    ).scalar_one_or_none()
    if existing is None:
        count = (
            await session.execute(
                select(func.count()).select_from(SavedLot).where(SavedLot.user_id == user.id)
            )
        ).scalar_one()
        if count >= MAX_SAVED_LOTS:
            raise AppError(SAVED_LOT_LIMIT, "Too many saved lots", 409)
        await session.execute(
            insert(SavedLot)
            .values(user_id=user.id, lot_id=lot_id)
            .on_conflict_do_nothing(constraint="uq_saved_lots_user_lot")
        )
        await session.commit()
        existing = (
            await session.execute(
                select(SavedLot).where(SavedLot.user_id == user.id, SavedLot.lot_id == lot_id)
            )
        ).scalar_one()
    return _out(existing, lot)


async def remove_saved_lot(session: AsyncSession, user: User, lot_id: str) -> None:
    """Idempotent: removing a lot that is not saved is not an error."""
    await session.execute(
        delete(SavedLot).where(SavedLot.user_id == user.id, SavedLot.lot_id == lot_id)
    )
    await session.commit()
