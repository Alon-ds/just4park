from datetime import UTC, date, datetime

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from services.public_lots_service.services.pricing import calculate_price
from services.public_lots_service.services.tariff_repository import (
    find_current_tariff,
    resolve_tariff_for_stay,
    resolve_tariffs_for_stays,
    upsert_operator,
    upsert_tariff,
)
from services.shared.models import LotStatus, ParkingOperator, ParkingTariff, PublicLot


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
    operator = await upsert_operator(
        db_session,
        operator_id="ahuzot_hahof_test",
        name="Ahuzot HaHof test operator",
        website_url="https://example.org/operator",
    )
    assert await upsert_operator(
        db_session,
        operator_id=operator.id,
        name=operator.name,
        website_url=operator.website_url,
    )
    common = {
        "lot_id": lot.id,
        "operator_id": operator.id,
        "source_name": "official test source",
        "source_url": "https://example.org/tariff",
        "effective_from": date(2026, 1, 1),
        "effective_until": None,
        "verification_status": "verified",
        "verified_at": datetime(2026, 12, 7, tzinfo=UTC),
        "raw_source_text": "Hourly rate: ILS 10",
        "rules": [{"type": "hourly", "amount_agorot": 1000, "increment_minutes": 60}],
        "discount_conditions": [
            {"type": "resident_discount", "percent": 75, "eligibility": "eligible resident"}
        ],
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
    assert first.operator_id == operator.id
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
    stale_version, stale_record = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        datetime(2026, 12, 7, 8, tzinfo=UTC),
        datetime(2026, 12, 7, 9, tzinfo=UTC),
        tariff_version=1,
    )
    assert stale_record is None
    assert calculate_price(duration_minutes=60, tariff=stale_version).status == "unavailable"
    selected_version, selected_record = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        datetime(2026, 12, 7, 8, tzinfo=UTC),
        datetime(2026, 12, 7, 9, tzinfo=UTC),
        tariff_version=2,
    )
    assert selected_record is not None and selected_record.version == 2
    assert calculate_price(duration_minutes=60, tariff=selected_version).total_agorot == 1200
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
async def test_search_tariff_batch_uses_one_database_read_for_multiple_lots(db_session) -> None:
    lots = [
        PublicLot(
            id=f"batch-tariff-lot-{index}",
            source_id=f"batch-tariff-source-{index}",
            name=f"Batch tariff lot {index}",
            lat=32.0 + index * 0.001,
            lon=34.0,
            status=LotStatus.UNKNOWN,
            city="tel_aviv",
        )
        for index in (1, 2)
    ]
    db_session.add_all(lots)
    await db_session.flush()
    for index, lot in enumerate(lots, start=1):
        await upsert_tariff(
            db_session,
            lot_id=lot.id,
            source_name=f"Batch test source {index}",
            source_url=f"https://example.org/tariff-{index}",
            effective_from=date(2026, 1, 1),
            effective_until=None,
            verification_status="verified",
            verified_at=datetime(2026, 12, 7, tzinfo=UTC),
            raw_source_text=f"Hourly rate: ILS {index * 10}",
            rules=[
                {
                    "type": "hourly",
                    "amount_agorot": index * 1000,
                    "increment_minutes": 60,
                }
            ],
        )
    await db_session.flush()

    tariff_reads = 0

    def count_tariff_reads(_connection, _cursor, statement, _parameters, _context, _many):
        nonlocal tariff_reads
        if "from parking_tariffs" in statement.lower():
            tariff_reads += 1

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count_tariff_reads)
    try:
        start = datetime(2026, 12, 7, 8, tzinfo=UTC)
        resolved = await resolve_tariffs_for_stays(
            db_session,
            {lot.id: (start, start.replace(hour=9)) for lot in lots},
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_tariff_reads)
    assert tariff_reads == 1
    assert len(resolved) == 2
    for index, lot in enumerate(lots, start=1):
        tariff, record = resolved[lot.id]
        assert record is not None
        assert calculate_price(duration_minutes=60, tariff=tariff).total_agorot == index * 1000


@pytest.mark.asyncio
async def test_requested_unverified_gis_version_resolves_as_estimate_without_substitution(
    db_session,
) -> None:
    lot = PublicLot(
        id="versioned-estimate-lot",
        source_id="versioned-estimate-source",
        name="Versioned estimate lot",
        lat=32.0,
        lon=34.0,
        status=LotStatus.UNKNOWN,
        city="tel_aviv",
    )
    db_session.add(lot)
    await db_session.flush()
    url = "https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970"
    first = await upsert_tariff(
        db_session,
        lot_id=lot.id,
        source_name="Tel Aviv GIS layer 970",
        source_url=url,
        effective_from=None,
        effective_until=None,
        verification_status="unverified",
        raw_source_text="tariff_day_text=16 ₪ לשעה ראשונה, then 4 ₪ per quarter hour",
        rules=[
            {
                "type": "first_hour_increment",
                "first_hour_agorot": 1600,
                "increment_minutes": 15,
                "increment_agorot": 400,
            }
        ],
    )
    second = await upsert_tariff(
        db_session,
        lot_id=lot.id,
        source_name="Tel Aviv GIS layer 970",
        source_url=url,
        effective_from=None,
        effective_until=None,
        verification_status="unverified",
        raw_source_text="tariff_day_text=17 ₪ לשעה ראשונה, then 4 ₪ per quarter hour",
        rules=[
            {
                "type": "first_hour_increment",
                "first_hour_agorot": 1700,
                "increment_minutes": 15,
                "increment_agorot": 400,
            }
        ],
    )
    await db_session.flush()
    assert (first.version, second.version) == (1, 2)

    arrival = datetime(2026, 12, 10, 10, tzinfo=UTC)
    stale, selected = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        arrival,
        arrival.replace(hour=12),
        tariff_version=first.version,
    )
    assert selected is None
    assert calculate_price(duration_minutes=120, tariff=stale).status == "unavailable"

    quote, selected = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        arrival,
        arrival.replace(hour=12),
        tariff_version=second.version,
    )
    assert selected is second
    assert quote.estimate_only is True
    result = calculate_price(duration_minutes=120, tariff=quote, arrival_at=arrival)
    assert (result.status, result.total_agorot) == ("estimated", 3300)

    nonexistent, selected = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        arrival,
        arrival.replace(hour=12),
        tariff_version=99,
    )
    assert selected is None
    assert calculate_price(duration_minutes=120, tariff=nonexistent).status == "unavailable"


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


@pytest.mark.asyncio
async def test_conflicting_verified_tariffs_for_same_period_fail_closed(db_session) -> None:
    lot = PublicLot(
        id="conflicting-tariffs-test-lot",
        source_id="conflicting-tariffs-test-source",
        name="Conflicting tariffs test lot",
        lat=32.0,
        lon=34.0,
        status=LotStatus.UNKNOWN,
        city="tel_aviv",
    )
    db_session.add(lot)
    await db_session.flush()
    for source, url, rate in (
        ("Municipality source", "https://example.org/municipality", 2400),
        ("Operator source", "https://example.org/operator", 3600),
    ):
        await upsert_tariff(
            db_session,
            lot_id=lot.id,
            source_name=source,
            source_url=url,
            effective_from=date(2026, 12, 1),
            effective_until=None,
            verification_status="verified",
            verified_at=datetime(2026, 12, 7, tzinfo=UTC),
            raw_source_text=f"Verified source evidence reports {rate} agorot per hour.",
            rules=[{"type": "hourly", "amount_agorot": rate, "increment_minutes": 60}],
        )

    tariff, record = await resolve_tariff_for_stay(
        db_session,
        lot.id,
        datetime(2026, 12, 8, 8, tzinfo=UTC),
        datetime(2026, 12, 8, 9, tzinfo=UTC),
    )

    assert record is None
    assert calculate_price(duration_minutes=60, tariff=tariff).status == "unavailable"


@pytest.mark.asyncio
async def test_tariff_history_prevents_operator_and_lot_deletion(db_session) -> None:
    lot = PublicLot(
        id="retained-tariff-history-lot",
        source_id="retained-tariff-history-source",
        name="Retained tariff history test lot",
        lat=32.0,
        lon=34.0,
        status=LotStatus.UNKNOWN,
        city="tel_aviv",
    )
    db_session.add(lot)
    await db_session.flush()
    await upsert_operator(
        db_session,
        operator_id="retained-test-operator",
        name="Retained test operator",
    )
    tariff = await upsert_tariff(
        db_session,
        lot_id=lot.id,
        operator_id="retained-test-operator",
        source_name="Retained history test source",
        source_url="https://example.org/retained-tariff",
        effective_from=date(2026, 12, 1),
        effective_until=None,
        verification_status="verified",
        verified_at=datetime(2026, 12, 7, tzinfo=UTC),
        raw_source_text="Test evidence that must remain auditable.",
        rules=[{"type": "hourly", "amount_agorot": 1000, "increment_minutes": 60}],
    )
    tariff_id = tariff.id
    await db_session.commit()

    with pytest.raises(IntegrityError):
        await db_session.delete(lot)
        await db_session.flush()
    await db_session.rollback()
    assert await db_session.get(ParkingTariff, tariff_id) is not None

    with pytest.raises(IntegrityError):
        await db_session.delete(await db_session.get(ParkingOperator, "retained-test-operator"))
        await db_session.flush()
    await db_session.rollback()
    assert await db_session.get(ParkingTariff, tariff_id) is not None
