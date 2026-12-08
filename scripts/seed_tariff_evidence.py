"""Seed tariff evidence from verified Ahuzot HaHof operator pages.

Run against the active database AFTER migrations reach a8f1d3c6e902.
Evidence is stored as unverified until confirmed against entrance signage.

Usage:
    python -m scripts.seed_tariff_evidence
"""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from services.public_lots_service.services.tariff_repository import (
    upsert_operator,
    upsert_tariff,
)

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5433/just4park",
)

COLLECTED_AT = datetime(2026, 12, 8, 9, 40, 0, tzinfo=UTC)

AHUZOT_OPERATOR = {
    "operator_id": "ahuzot_hahof",
    "name": "Ahuzot HaHof",
    "website_url": "https://www.ahuzot.co.il",
}

# Evidence from operator pages fetched 2026-12-08.
# All classified unverified: operator states entrance signage controls actual charge.
TARIFF_EVIDENCE: list[dict] = [
    {
        "lot_id": "tlv_21",
        "source_name": "Ahuzot HaHof operator page",
        "source_url": "https://www.ahuzot.co.il/Parking/ParkingDetails/?ID=1",
        "raw_source_text": (
            "Arlozorov Park and Ride. 24/7. Single entry fee 36 NIS, valid 24 hours "
            "from vehicle entry time. 15-minute grace period. 75% resident discount for "
            "Tel Aviv-Yafo residents. Credit card and mobile app only."
        ),
        "rules": [
            {"type": "fixed_entry", "amount_agorot": 3600, "valid_minutes": 1440},
            {"type": "free_stay", "minutes": 15},
        ],
        "discount_conditions": [],
    },
    {
        "lot_id": "tlv_22",
        "source_name": "Ahuzot HaHof operator page",
        "source_url": "https://www.ahuzot.co.il/Parking/ParkingDetails/?ID=28",
        "raw_source_text": (
            "The Station. 24/7. Single entry fee 36 NIS, valid 24 hours. "
            "15-minute grace period. 75% resident discount for Tel Aviv-Yafo residents. "
            "Credit card and mobile app only. Entrance signage controls actual charge."
        ),
        "rules": [
            {"type": "fixed_entry", "amount_agorot": 3600, "valid_minutes": 1440},
            {"type": "free_stay", "minutes": 15},
        ],
        "discount_conditions": [],
    },
    {
        "lot_id": "tlv_13",
        "source_name": "Ahuzot HaHof operator page",
        "source_url": "https://www.ahuzot.co.il/Parking/ParkingDetails/?ID=10",
        "raw_source_text": (
            "Golda, Berkovich 7, Tel Aviv. 24/7. Sun-Thu 07:00-16:00 and Fri/holiday eve "
            "07:00-11:00: 24 NIS per hour, billed per minute. Evenings, weekends and "
            "holidays: single entry 36 NIS. 15-minute grace period. 50% resident discount "
            "for Tel Aviv-Yafo residents. Credit card and mobile app only."
        ),
        "rules": [
            {"type": "hourly", "amount_agorot": 2400, "increment_minutes": 1},
        ],
        "discount_conditions": [],
    },
    {
        "lot_id": "tlv_170",
        "source_name": "Ahuzot HaHof operator page",
        "source_url": "https://www.ahuzot.co.il/Parking/ParkingDetails/?ID=135",
        "raw_source_text": (
            "Rothschild Edge of Boulevard. 24/7. Sun-Thu 07:00-22:00: 24 NIS per hour. "
            "Night and weekend: single entry 36 NIS. 15-minute grace period. "
            "75% resident discount for Tel Aviv-Yafo residents. "
            "Entrance signage controls actual charge."
        ),
        "rules": [
            {"type": "hourly", "amount_agorot": 2400, "increment_minutes": 1},
        ],
        "discount_conditions": [],
    },
    {
        "lot_id": "tlv_11",
        "source_name": "Ahuzot HaHof operator page",
        "source_url": "https://www.ahuzot.co.il/Parking/ParkingDetails/?ID=45",
        "raw_source_text": (
            "Tel Nordau. 24/7. Sun-Fri 07:00-19:00: 24 NIS per hour. "
            "Night and weekend: single entry 36 NIS. 15-minute grace period. "
            "50% resident discount for Tel Aviv-Yafo residents. "
            "Entrance signage controls actual charge."
        ),
        "rules": [
            {"type": "hourly", "amount_agorot": 2400, "increment_minutes": 1},
        ],
        "discount_conditions": [],
    },
    {
        "lot_id": "tlv_42",
        "source_name": "Ahuzot HaHof operator page",
        "source_url": "https://www.ahuzot.co.il/Parking/ParkingDetails/default.aspx?ID=94",
        "raw_source_text": (
            "Culture Hall. 24/7. Sun-Fri 07:00-22:00: 24 NIS per hour. "
            "Night and weekend: single entry 36 NIS. 15-minute grace period. "
            "75% resident discount for Tel Aviv-Yafo residents. "
            "Entrance signage controls actual charge."
        ),
        "rules": [
            {"type": "hourly", "amount_agorot": 2400, "increment_minutes": 1},
        ],
        "discount_conditions": [],
    },
    {
        "lot_id": "tlv_48",
        "source_name": "Ahuzot HaHof operator page",
        "source_url": "https://www.ahuzot.co.il/Parking/ParkingDetails/?ID=24",
        "raw_source_text": (
            "Carmel 1. Sun-Fri 07:00-18:00: 24 NIS per hour. "
            "Night and weekend: single entry 36 NIS. 15-minute grace period. "
            "50% resident discount for Tel Aviv-Yafo residents. "
            "Entrance signage controls actual charge."
        ),
        "rules": [
            {"type": "hourly", "amount_agorot": 2400, "increment_minutes": 1},
        ],
        "discount_conditions": [],
    },
    {
        "lot_id": "tlv_66",
        "source_name": "Ahuzot HaHof operator page",
        "source_url": "https://www.ahuzot.co.il/Parking/ParkingDetails/?ID=42",
        "raw_source_text": (
            "Sheraton. Sun-Sat 06:00-18:00: 24 NIS per hour. "
            "Night: single entry 36 NIS. 15-minute grace period. "
            "50% resident discount for Tel Aviv-Yafo residents. "
            "Entrance signage controls actual charge."
        ),
        "rules": [
            {"type": "hourly", "amount_agorot": 2400, "increment_minutes": 1},
        ],
        "discount_conditions": [],
    },
    {
        "lot_id": "tlv_19",
        "source_name": "Tel Aviv GIS layer 970",
        "source_url": "https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        "raw_source_text": (
            "Solalim. Sun-Thu 07:00-19:00: 20 NIS per hour. "
            "Night: single entry 30 NIS. 75% resident discount. "
            "No exact official operator page identified."
        ),
        "rules": [
            {"type": "hourly", "amount_agorot": 2000, "increment_minutes": 60},
        ],
        "discount_conditions": [],
    },
]


async def main() -> None:
    engine = create_async_engine(DATABASE_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as session:
        async with session.begin():
            operator = await upsert_operator(session, **AHUZOT_OPERATOR)
            print(f"Operator: {operator.id} ({operator.name})")

            for evidence in TARIFF_EVIDENCE:
                operator_id = "ahuzot_hahof" if "Ahuzot" in evidence["source_name"] else None
                record = await upsert_tariff(
                    session,
                    lot_id=evidence["lot_id"],
                    operator_id=operator_id,
                    source_name=evidence["source_name"],
                    source_url=evidence["source_url"],
                    raw_source_text=evidence["raw_source_text"],
                    effective_from=date(2026, 1, 1),
                    effective_until=None,
                    verification_status="unverified",
                    rules=evidence["rules"],
                    discount_conditions=evidence.get("discount_conditions", []),
                    collected_at=COLLECTED_AT,
                )
                print(
                    f"  {evidence['lot_id']}: v{record.version} "
                    f"({record.verification_status}) "
                    f"fingerprint={record.source_fingerprint[:12]}..."
                )

    await engine.dispose()
    print(f"\nSeeded {len(TARIFF_EVIDENCE)} tariff evidence records (all unverified).")
    print("To activate pricing, verify individual tariffs against entrance signage.")


if __name__ == "__main__":
    asyncio.run(main())
