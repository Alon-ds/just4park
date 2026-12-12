import json
from pathlib import Path

import pytest
from dataclasses import replace
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine
from services.shared.models import ParkingTariff
from tests.public_lots_service.conftest import add_lot

from scripts.import_pricing_policy_v2 import apply, prepare_policy_batch


POLICY = Path("reports/audits/pricing_policy_v2_94_rds_change_set.json")


def test_policy_batch_preserves_94_lots_and_pango_count() -> None:
    batch = prepare_policy_batch(json.loads(POLICY.read_text()), source_bytes=POLICY.read_bytes())
    assert len(batch.records) == 94
    assert sum(record.pricing_label_he == "פנגו" for record in batch.records) == 31
    assert batch.apply_allowed is False


def test_policy_batch_rejects_duplicate_lot() -> None:
    payload = json.loads(POLICY.read_text())
    payload["records"].append(payload["records"][0])
    with pytest.raises(ValueError, match="94|duplicate"):
        prepare_policy_batch(payload, source_bytes=b"invalid")


@pytest.mark.asyncio
async def test_policy_import_is_idempotent_in_isolated_database(db_session) -> None:
    await add_lot(db_session, "tlv_11", 32.08, 34.77)
    await db_session.commit()
    batch = prepare_policy_batch(json.loads(POLICY.read_text()), source_bytes=POLICY.read_bytes())
    one = replace(batch, records=(next(r for r in batch.records if r.lot_id == "tlv_11"),), apply_allowed=True)
    test_engine = create_async_engine("postgresql+asyncpg://j4p_test_runner:z10keyyPYK20efXOpQu24V4dY3RZximeXAhVBxS5lqqa_Vg2@localhost:5433/just4park_test")
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    assert await apply(one, factory) == 1
    assert await apply(one, factory) == 0
    rows = (await db_session.scalars(select(ParkingTariff).where(ParkingTariff.lot_id == "tlv_11"))).all()
    assert len(rows) == 1
    await test_engine.dispose()
