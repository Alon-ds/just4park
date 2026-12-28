from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from scripts.data_import import import_legacy_gis_tariffs as importer
from scripts.data_import.import_legacy_gis_tariffs import (
    _observations,
    apply_batch,
    restore_batch,
    retire_batch,
    validate_fingerprint_allowlist,
)
from services.public_lots_service.services.gis_client import GISLotRaw
from services.shared.models import (
    LotStatus,
    ParkingOperator,
    ParkingTariff,
    PublicLot,
    TariffImportBatch,
)


def test_allowlist_rejects_unexpected_lot_and_fingerprint() -> None:
    allowed = {"tlv_2000": "a" * 64}
    with pytest.raises(ValueError, match="unexpected tariff fingerprint"):
        validate_fingerprint_allowlist({"tlv_2000": "b" * 64}, allowed)
    with pytest.raises(ValueError, match="unexpected lot IDs"):
        validate_fingerprint_allowlist({"tlv_9999": "a" * 64}, allowed)


def test_allowlist_requires_exact_lot_and_fingerprint_set() -> None:
    with pytest.raises(ValueError, match="missing allowlisted lot IDs"):
        validate_fingerprint_allowlist({}, {"tlv_2000": "a" * 64})
    validate_fingerprint_allowlist({"tlv_2000": "a" * 64}, {"tlv_2000": "a" * 64})


@pytest.mark.asyncio
async def test_import_batch_is_idempotent_and_retirement_is_reversible(db_session) -> None:
    db_session.add(
        PublicLot(
            id="tlv_2000",
            source_id="2000",
            name="Fixture lot",
            lat=32.0,
            lon=34.0,
            status=LotStatus.UNKNOWN,
            city="tel_aviv",
        )
    )
    await db_session.commit()
    source = GISLotRaw(
        lot_id="2000",
        name="Fixture lot",
        lat=32.0,
        lon=34.0,
        status=LotStatus.UNKNOWN,
        address="Example 1",
        tariff_day_text="ללא תשלום",
    )
    observations = _observations([source])
    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    collected = datetime(2026, 12, 10, 7, 5, 39, tzinfo=UTC)

    batch_id, inserted = await apply_batch(observations, collected, session_factory=factory)
    duplicate_id, duplicate_inserted = await apply_batch(
        observations, collected, session_factory=factory
    )
    assert duplicate_id == batch_id
    assert inserted == 1
    assert duplicate_inserted == 0

    assert await retire_batch(batch_id, session_factory=factory) == 1
    async with factory() as check:
        tariff = await check.scalar(select(ParkingTariff))
        batch = await check.get(TariffImportBatch, batch_id)
        count = await check.scalar(select(func.count()).select_from(ParkingTariff))
    assert count == 1
    assert tariff.verification_status == "retired"
    assert batch.state == "retired"

    assert await restore_batch(batch_id, session_factory=factory) == 1
    async with factory() as check:
        tariff = await check.scalar(select(ParkingTariff))
        batch = await check.get(TariffImportBatch, batch_id)
    assert tariff.verification_status == "unverified"
    assert batch.state == "applied"
    assert batch.retired_at is None


@pytest.mark.asyncio
async def test_failed_import_rolls_back_all_versions_and_batch(db_session, monkeypatch) -> None:
    for lot_id in ("tlv_2000", "tlv_2001"):
        db_session.add(
            PublicLot(
                id=lot_id,
                source_id=lot_id.removeprefix("tlv_"),
                name=f"Fixture {lot_id}",
                lat=32.0,
                lon=34.0,
                status=LotStatus.UNKNOWN,
                city="tel_aviv",
            )
        )
    await db_session.commit()
    observations = _observations(
        [
            GISLotRaw(
                lot_id=lot_id.removeprefix("tlv_"),
                name=f"Fixture {lot_id}",
                lat=32.0,
                lon=34.0,
                status=LotStatus.UNKNOWN,
                address="Example 1",
                tariff_day_text="ללא תשלום",
            )
            for lot_id in ("tlv_2000", "tlv_2001")
        ]
    )
    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    original_upsert = importer.upsert_tariff
    calls = 0

    async def fail_second_version(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("injected tariff write failure")
        return await original_upsert(*args, **kwargs)

    monkeypatch.setattr(importer, "upsert_tariff", fail_second_version)
    with pytest.raises(RuntimeError, match="injected tariff write failure"):
        await apply_batch(
            observations,
            datetime(2026, 12, 10, 7, 5, 39, tzinfo=UTC),
            session_factory=factory,
        )

    async with factory() as check:
        tariff_count = await check.scalar(select(func.count()).select_from(ParkingTariff))
        batch_count = await check.scalar(select(func.count()).select_from(TariffImportBatch))
        operator_count = await check.scalar(select(func.count()).select_from(ParkingOperator))
    assert (tariff_count, batch_count, operator_count) == (0, 0, 0)
