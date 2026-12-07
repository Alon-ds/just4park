from datetime import UTC, date, datetime

import pytest

from services.public_lots_service.services.pricing import calculate_price
from services.public_lots_service.services.tariff_repository import (
    find_current_tariff,
    resolve_tariff_for_stay,
    upsert_tariff,
)
from services.shared.models import LotStatus, PublicLot


@pytest.mark.asyncio
async def test_tariff_ingestion_is_idempotent_and_versions_changed_evidence(db_session) -> None:
    lot = PublicLot(
        id="tariff-test-lot",
        source_id="tariff-test-source",
        name="Test lot",
        lat=32.0,
        lon=34.0,
        status=LotStatus.UNKNOWN,
        city="tel_aviv",
    )
    db_session.add(lot)
    await db_session.flush()
    common = {
        "lot_id": lot.id,
        "source_name": "official test source",
        "source_url": "https://example.org/tariff",
        "effective_from": date(2026, 1, 1),
        "effective_until": None,
        "verification_status": "verified",
        "verified_at": datetime(2026, 12, 7, tzinfo=UTC),
        "raw_source_text": "Hourly rate: ILS 10",
        "rules": [{"type": "hourly", "amount_agorot": 1000, "increment_minutes": 60}],
    }

    first = await upsert_tariff(db_session, **common)
    repeated = await upsert_tariff(db_session, **common)
    changed = await upsert_tariff(
        db_session,
        **{
            **common,
            "raw_source_text": "Hourly rate: ILS 12",
            "rules": [{"type": "hourly", "amount_agorot": 1200, "increment_minutes": 60}],
        },
    )

    assert first.version == repeated.version == 1
    assert changed.version == 2
    current = await find_current_tariff(
        db_session, lot.id, datetime(2026, 12, 7, tzinfo=UTC).date()
    )
    assert current is not None
    assert current.version == 2
    assert current.rules[0]["amount_agorot"] == 1200
    calculator_tariff, resolved_record = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        datetime(2026, 12, 7, 8, tzinfo=UTC),
        datetime(2026, 12, 7, 9, tzinfo=UTC),
    )
    assert resolved_record is not None and resolved_record.version == 2
    assert calculate_price(duration_minutes=60, tariff=calculator_tariff).total_agorot == 1200
    scheduled = await upsert_tariff(
        db_session,
        **{
            **common,
            "raw_source_text": "Weekend hourly rate: ILS 12",
            "rules": [
                {
                    "type": "hourly",
                    "amount_agorot": 1200,
                    "increment_minutes": 60,
                    "weekdays": [4, 5],
                }
            ],
        },
    )
    assert scheduled.version == 3
    unsupported_tariff, _ = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        datetime(2026, 12, 7, 8, tzinfo=UTC),
        datetime(2026, 12, 7, 9, tzinfo=UTC),
    )
    assert calculate_price(duration_minutes=60, tariff=unsupported_tariff).status == "unavailable"
