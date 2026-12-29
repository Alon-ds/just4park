"""Verify a tariff record by lot ID after confirming against entrance signage.

Usage:
    python -m scripts.data_import.verify_tariff tlv_21 tlv_22
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from services.shared.models import ParkingTariff

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5433/just4park",
)


async def verify_lot_tariffs(lot_ids: list[str]) -> None:
    """Mark the newest unverified tariff of each given lot as verified (with the time), after the
    operator has checked it against the signs at the entrance. A lot with no unverified tariff
    is reported and skipped.
    """
    engine = create_async_engine(DATABASE_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    now = datetime.now(UTC)

    async with Session() as session:
        async with session.begin():
            for lot_id in lot_ids:
                records = list(
                    (
                        await session.scalars(
                            select(ParkingTariff)
                            .where(
                                ParkingTariff.lot_id == lot_id,
                                ParkingTariff.verification_status == "unverified",
                            )
                            .order_by(ParkingTariff.version.desc())
                        )
                    ).all()
                )
                if not records:
                    print(f"  {lot_id}: no unverified tariff found")
                    continue
                latest = records[0]
                await session.execute(
                    update(ParkingTariff)
                    .where(ParkingTariff.id == latest.id)
                    .values(verification_status="verified", verified_at=now)
                )
                print(f"  {lot_id}: v{latest.version} verified (source: {latest.source_name})")

    await engine.dispose()
    print(f"\nVerified {len(lot_ids)} lot tariffs at {now.isoformat()}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.data_import.verify_tariff <lot_id> [lot_id ...]")
        sys.exit(1)
    asyncio.run(verify_lot_tariffs(sys.argv[1:]))
