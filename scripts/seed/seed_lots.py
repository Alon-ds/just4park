"""Seed public lots and current snapshots from the live Tel Aviv GIS layer."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.gis_client import fetch_layer_970
from services.public_lots_service.services.ingestion import ingest_lots
from services.shared.database import SessionLocal

logger = logging.getLogger(__name__)


async def seed(session: AsyncSession) -> dict[str, int]:
    raws = await fetch_layer_970()
    if not raws:
        raise SystemExit(
            "GIS returned no lots; refusing to create demo parking data. "
            "Fix GIS access and retry (see docs/deployment.md)."
        )
    return await ingest_lots(session, raws, source="live")


async def main() -> None:
    async with SessionLocal() as session:
        print(await seed(session))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
