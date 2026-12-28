from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select

from scripts.data_import import import_tariff_hourly_estimates as importer
from scripts.data_import.import_tariff_hourly_estimates import (
    EstimateBatch,
    apply_batch,
    prepare_estimate_batch,
    restore_batch,
    retire_batch,
)
from services.public_lots_service.services.tariff_repository import upsert_tariff
from services.shared.models import ParkingTariff, PublicLot


def _payload(*, lot_id: str = "tlv_12", amounts: list[int | None] | None = None) -> dict:
    amounts = amounts if amounts is not None else [0] + [1800] * 23
    return {
        "schema": "tariff_hourly_estimates_94_v1",
        "currency": "ILS",
        "timezone": "Asia/Jerusalem",
        "import_allowed": False,
        "records": [
            {
                "lot_id": lot_id,
                "source_url": "https://example.org/tariff",
                "verification_status": "unverified",
                "hourly_prices": [
                    {
                        "local_hour": hour,
                        "amount_agorot": amount,
                        "currency": "ILS",
                        "calculation_status": "estimated",
                        "basis": "test estimate",
                    }
                    for hour, amount in enumerate(amounts)
                ],
                "estimate_method": "source_value_expanded_to_24_hours",
                "limitations": ["One-hour estimate only."],
            }
        ],
    }


def test_preparation_preserves_explicit_zero_and_unknown() -> None:
    batch = prepare_estimate_batch(
        _payload(amounts=[0, None, *([1200] * 22)]),
        source_bytes=b"test source",
        expected_count=1,
    )

    amounts = batch.records[0].amounts_agorot_by_local_hour
    assert amounts[:2] == (0, None)
    assert len(amounts) == 24
    assert batch.apply_allowed is False


def test_preparation_rejects_duplicate_local_hours() -> None:
    payload = _payload()
    payload["records"][0]["hourly_prices"][1]["local_hour"] = 0

    with pytest.raises(ValueError, match="hours 0 through 23 exactly once"):
        prepare_estimate_batch(payload, source_bytes=b"test source", expected_count=1)


@pytest.mark.asyncio
async def test_apply_is_idempotent_and_preserves_verified_tariff(db_session) -> None:
    lot_id = "tlv_12"
    db_session.add(PublicLot(id=lot_id, source_id="12", name="Lot 12", lat=32.0, lon=34.0))
    await db_session.flush()
    await upsert_tariff(
        db_session,
        lot_id=lot_id,
        source_name="Verified operator tariff",
        source_url="https://example.org/verified",
        effective_from=date(2026, 1, 1),
        effective_until=None,
        verification_status="verified",
        verified_at=datetime(2026, 1, 1, tzinfo=UTC),
        raw_source_text="Verified tariff remains unchanged.",
        rules=[{"type": "hourly", "amount_agorot": 900, "increment_minutes": 60}],
    )
    await db_session.commit()
    factory = db_session.bind

    # Use the fixture engine's sessionmaker so apply/rollback owns its transaction.
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    session_factory = async_sessionmaker(factory, class_=AsyncSession, expire_on_commit=False)
    batch = prepare_estimate_batch(
        _payload(lot_id=lot_id), source_bytes=b"test source", expected_count=1
    )
    approved_for_test = EstimateBatch(
        batch_id=batch.batch_id,
        source_sha256=batch.source_sha256,
        input_path=batch.input_path,
        apply_allowed=True,
        records=batch.records,
    )

    first = await apply_batch(approved_for_test, session_factory=session_factory)
    second = await apply_batch(approved_for_test, session_factory=session_factory)

    assert first.inserted == 1 and second.inserted == 0
    async with session_factory() as check:
        rows = list(
            (await check.scalars(select(ParkingTariff).where(ParkingTariff.lot_id == lot_id))).all()
        )
        assert sum(row.verification_status == "verified" for row in rows) == 1
        estimate = next(row for row in rows if row.source_name == "Manual hourly estimate grid")
        assert estimate.verification_status == "unverified"
        assert estimate.rules[0]["amounts_agorot_by_local_hour"][0] == 0


@pytest.mark.asyncio
async def test_retire_and_restore_only_affect_the_import_batch(db_session) -> None:
    lot_id = "tlv_12"
    db_session.add(PublicLot(id=lot_id, source_id="12", name="Lot 12", lat=32.0, lon=34.0))
    await db_session.commit()
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    session_factory = async_sessionmaker(
        db_session.bind, class_=AsyncSession, expire_on_commit=False
    )
    batch = prepare_estimate_batch(_payload(), source_bytes=b"test source", expected_count=1)
    approved_for_test = EstimateBatch(
        batch_id=batch.batch_id,
        source_sha256=batch.source_sha256,
        input_path=batch.input_path,
        apply_allowed=True,
        records=batch.records,
    )
    await apply_batch(approved_for_test, session_factory=session_factory)

    assert await retire_batch(batch.batch_id, session_factory=session_factory) == 1
    assert await restore_batch(batch.batch_id, session_factory=session_factory) == 1
    async with session_factory() as check:
        statuses = list((await check.scalars(select(ParkingTariff.verification_status))).all())
    assert statuses == ["unverified"]


@pytest.mark.asyncio
async def test_failed_batch_rolls_back_every_estimate(db_session, monkeypatch) -> None:
    lot_ids = ("tlv_12", "tlv_13")
    for lot_id in lot_ids:
        db_session.add(
            PublicLot(
                id=lot_id, source_id=lot_id.removeprefix("tlv_"), name=lot_id, lat=32.0, lon=34.0
            )
        )
    await db_session.commit()
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    session_factory = async_sessionmaker(
        db_session.bind, class_=AsyncSession, expire_on_commit=False
    )
    payload = _payload()
    payload["records"].append({**payload["records"][0], "lot_id": "tlv_13"})
    batch = prepare_estimate_batch(payload, source_bytes=b"rollback source", expected_count=2)
    approved_for_test = EstimateBatch(
        batch_id=batch.batch_id,
        source_sha256=batch.source_sha256,
        input_path=batch.input_path,
        apply_allowed=True,
        records=batch.records,
    )
    real_upsert = importer.upsert_tariff
    calls = 0

    async def fail_second(session, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("injected second-record failure")
        return await real_upsert(session, **kwargs)

    monkeypatch.setattr(importer, "upsert_tariff", fail_second)
    with pytest.raises(RuntimeError, match="injected second-record failure"):
        await apply_batch(approved_for_test, session_factory=session_factory)

    async with session_factory() as check:
        count = await check.scalar(select(func.count()).select_from(ParkingTariff))
    assert count == 0
