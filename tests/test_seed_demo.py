import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from scripts.seed import seed_demo, seed_lots
from services.public_lots_service.services.demo_lot import seed_demo_lot
from services.public_lots_service.services.gis_client import GISLotRaw
from services.shared.config import settings
from services.shared.models import (
    AvailabilityWindow,
    Booking,
    BookingStatus,
    Listing,
    LotStatus,
    OccupancySnapshot,
    Payment,
    PublicLot,
    Routine,
    User,
)

TABLES = [
    User,
    Listing,
    AvailabilityWindow,
    Booking,
    Payment,
    Routine,
    PublicLot,
    OccupancySnapshot,
]


async def counts(session: AsyncSession) -> dict[str, int]:
    return {
        t.__name__: int(await session.scalar(select(func.count()).select_from(t)) or 0)
        for t in TABLES
    }


async def test_seed_demo_is_idempotent(db_session: AsyncSession, monkeypatch) -> None:
    async def live_gis() -> list[GISLotRaw]:
        return [GISLotRaw("1", "Live lot", 32.07, 34.77, LotStatus.AVAILABLE, 10.0, 5.0)]

    monkeypatch.setattr(seed_lots, "fetch_layer_970", live_gis)
    first = await seed_demo.seed(db_session)
    after_first = await counts(db_session)
    second = await seed_demo.seed(db_session)
    assert await counts(db_session) == after_first
    assert second == {"listings": 0, "bookings": 0, "routines": 0}
    assert first["listings"] == 5 and first["bookings"] == 10 and first["routines"] == 2

    assert after_first["User"] == 3
    assert after_first["Payment"] == 10
    emails = set((await db_session.execute(select(User.email))).scalars())
    assert emails == {f"{n}@demo.just4park" for n in ("driver", "host", "both")}
    subs = set((await db_session.execute(select(User.google_sub))).scalars())
    assert subs == {f"dev:{e}" for e in emails}
    statuses = set((await db_session.execute(select(Booking.status))).scalars())
    assert {BookingStatus.CONFIRMED, BookingStatus.COMPLETED, BookingStatus.CANCELLED} <= statuses


async def test_seed_demo_tolerates_existing_user(db_session: AsyncSession, monkeypatch) -> None:
    async def live_gis() -> list[GISLotRaw]:
        return [GISLotRaw("1", "Live lot", 32.07, 34.77, LotStatus.AVAILABLE, 10.0, 5.0)]

    monkeypatch.setattr(seed_lots, "fetch_layer_970", live_gis)
    db_session.add(User(email=seed_demo.HOST, google_sub="dev:other", roles=["driver"]))
    await db_session.commit()
    await seed_demo.seed(db_session)
    host = (await db_session.execute(select(User).where(User.email == seed_demo.HOST))).scalar_one()
    assert host.roles == ["host"]
    assert await db_session.scalar(select(func.count()).select_from(User)) == 3


async def test_seed_demo_refuses_production_before_database_access(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    async with AsyncSession() as session:
        with pytest.raises(RuntimeError, match="development environment"):
            await seed_demo.seed(session)


async def test_demo_lot_row_does_not_stop_the_real_lots(
    db_session: AsyncSession, monkeypatch
) -> None:
    async def live_gis() -> list[GISLotRaw]:
        return [GISLotRaw("1", "Live lot", 32.07, 34.77, LotStatus.AVAILABLE, 10.0, 5.0)]

    monkeypatch.setattr(seed_lots, "fetch_layer_970", live_gis)
    await seed_demo_lot(db_session)
    assert (await seed_demo.seed(db_session))["lots_seeded"] == 1
    assert int(await db_session.scalar(select(func.count()).select_from(PublicLot)) or 0) > 1
