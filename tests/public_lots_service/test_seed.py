from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from scripts.seed import seed_lots
from services.shared.models import PublicLot


async def test_seed_refuses_demo_data_when_gis_is_empty(db_session: AsyncSession, monkeypatch):
    import pytest

    async def no_gis() -> list:
        return []

    monkeypatch.setattr(seed_lots, "fetch_layer_970", no_gis)
    with pytest.raises(SystemExit, match="refusing to create demo parking data"):
        await seed_lots.seed(db_session)
    assert await db_session.scalar(select(func.count()).select_from(PublicLot)) == 0


async def test_real_gis_data_keeps_live_source(db_session: AsyncSession, monkeypatch):
    from services.public_lots_service.services.gis_client import GISLotRaw
    from services.shared.models import LotStatus, OccupancySnapshot

    async def gis() -> list:
        return [GISLotRaw("1", "A", 32.07, 34.77, LotStatus.AVAILABLE, 10.0, 5.0)]

    monkeypatch.setattr(seed_lots, "fetch_layer_970", gis)
    await seed_lots.seed(db_session)
    sources = set((await db_session.execute(select(OccupancySnapshot.source))).scalars().all())
    assert sources == {"live"}


async def test_real_gis_metadata_is_persisted(db_session: AsyncSession, monkeypatch):
    from services.public_lots_service.services.gis_client import GISLotRaw
    from services.shared.models import LotStatus

    async def gis() -> list:
        return [
            GISLotRaw(
                "1",
                "A",
                32.07,
                34.77,
                LotStatus.AVAILABLE,
                10.0,
                5.0,
                address="1 Main Street",
                capacity=120,
                tariff_daily=25.0,
                tariff_notes="Daily maximum",
                opening_hours="06:00-23:00",
            )
        ]

    monkeypatch.setattr(seed_lots, "fetch_layer_970", gis)
    await seed_lots.seed(db_session)
    lot = await db_session.get(PublicLot, "tlv_1")
    assert lot is not None
    assert lot.address == "1 Main Street"
    assert lot.capacity == 120
    assert lot.tariff_daily == 25.0
    assert lot.tariff_notes == "Daily maximum"
    assert lot.opening_hours == "06:00-23:00"
