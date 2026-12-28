"""Purge occupancy snapshots older than the 90-day forecast history window."""

import asyncio
from datetime import UTC, datetime

from services.public_lots_service.services.forecast_training import prune_old_snapshots
from services.shared.database import SessionLocal


async def main() -> None:
    """Delete the occupancy snapshots older than the 90-day history window and print how many were
    deleted.
    """
    async with SessionLocal() as session:
        deleted = await prune_old_snapshots(session, datetime.now(UTC))
        await session.commit()
    print(f"pruned {deleted} expired occupancy snapshot(s)")


if __name__ == "__main__":
    asyncio.run(main())
