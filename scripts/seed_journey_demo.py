"""Seed deterministic parking candidates in the explicitly named local journey demo DB."""

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from services.shared.config import settings
from services.shared.models import PublicLot

DEMO_DATABASE_NAME = "just4park_journey_demo"
DEMO_LOTS = (
    ("fixture-candidate-a", "Demo parking A", 32.0708, 34.7766),
    ("fixture-candidate-b", "Demo parking B", 32.0710, 34.7778),
    ("fixture-candidate-c", "Demo parking C", 32.0698, 34.7770),
)


async def seed() -> None:
    if settings.ENV != "dev" or not settings.DATABASE_URL.endswith(f"/{DEMO_DATABASE_NAME}"):
        raise RuntimeError("journey demo seed requires ENV=dev and the named demo database")
    engine = create_async_engine(settings.DATABASE_URL)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        for lot_id, name, lat, lon in DEMO_LOTS:
            if await session.get(PublicLot, lot_id) is not None:
                continue
            session.add(
                PublicLot(
                    id=lot_id,
                    source_id=lot_id,
                    name=name,
                    lat=lat,
                    lon=lon,
                    city="tel_aviv",
                )
            )
        await session.commit()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
