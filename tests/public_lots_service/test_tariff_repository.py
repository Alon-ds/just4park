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


@pytest.mark.asyncio
async def test_unverified_source_evidence_can_be_stored_without_inventing_effective_date(
    db_session,
) -> None:
    lot = PublicLot(
        id="official-source-test-lot",
        source_id="official-source-test-id",
        name="Official source test lot",
        lat=32.0,
        lon=34.0,
        status=LotStatus.UNKNOWN,
        city="tel_aviv",
    )
    db_session.add(lot)
    await db_session.flush()
    operator_record = await upsert_tariff(
        db_session,
        lot_id=lot.id,
        source_name="Official operator page",
        source_url="https://example.org/operator-tariff",
        effective_from=None,
        effective_until=None,
        verification_status="unverified",
        raw_source_text="Operator web tariff observed; on-site sign and effective date not confirmed.",
        rules=[
            {"type": "fixed_entry", "amount_agorot": 3600, "valid_minutes": 1440},
            {"type": "free_stay", "minutes": 15},
        ],
    )
    gis_record = await upsert_tariff(
        db_session,
        lot_id=lot.id,
        source_name="Municipality GIS",
        source_url="https://example.org/municipality-tariff",
        effective_from=None,
        effective_until=None,
        verification_status="unverified",
        raw_source_text="Municipality GIS reports a conflicting tariff; effective date unavailable.",
        rules=[{"type": "fixed_entry", "amount_agorot": 2400, "valid_minutes": 1440}],
    )

    assert operator_record.version == 1
    assert gis_record.version == 2
    assert operator_record.effective_from is None
    assert gis_record.effective_from is None
    assert (await find_current_tariff(db_session, lot.id, date(2026, 12, 7))) is None
    resolved, record = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        datetime(2026, 12, 8, 0, tzinfo=UTC),
        datetime(2026, 12, 8, 1, tzinfo=UTC),
    )
    assert record is None
    assert calculate_price(duration_minutes=60, tariff=resolved).status == "unavailable"

    with pytest.raises(ValueError, match="effective-from date"):
        await upsert_tariff(
            db_session,
            lot_id=lot.id,
            source_name="Verified tariff without an effective date",
            source_url="https://example.org/verified-tariff",
            effective_from=None,
            effective_until=None,
            verification_status="verified",
            verified_at=datetime(2026, 12, 7, tzinfo=UTC),
            raw_source_text="Verification cannot omit the confirmed effective date.",
            rules=[{"type": "fixed_entry", "amount_agorot": 3600, "valid_minutes": 1440}],
        )


@pytest.mark.asyncio
async def test_verified_fixed_entry_and_free_stay_rules_resolve_to_exact_quotes(db_session) -> None:
    lot = PublicLot(
        id="fixed-entry-test-lot",
        source_id="fixed-entry-test-source",
        name="Fixed entry test lot",
        lat=32.0,
        lon=34.0,
        status=LotStatus.UNKNOWN,
        city="tel_aviv",
    )
    db_session.add(lot)
    await db_session.flush()
    await upsert_tariff(
        db_session,
        lot_id=lot.id,
        source_name="Synthetic verified test tariff",
        source_url="https://example.org/fixed-entry-tariff",
        effective_from=date(2026, 12, 7),
        effective_until=None,
        verification_status="verified",
        verified_at=datetime(2026, 12, 7, tzinfo=UTC),
        raw_source_text="Synthetic test tariff: ILS 36 per entry valid 24 hours; first 15 minutes free.",
        rules=[
            {"type": "fixed_entry", "amount_agorot": 3600, "valid_minutes": 1440},
            {"type": "free_stay", "minutes": 15},
        ],
    )

    tariff, record = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        datetime(2026, 12, 8, 8, tzinfo=UTC),
        datetime(2026, 12, 8, 8, 15, tzinfo=UTC),
    )

    assert record is not None
    assert calculate_price(duration_minutes=15, tariff=tariff).total_agorot == 0
    assert calculate_price(duration_minutes=16, tariff=tariff).total_agorot == 3600
