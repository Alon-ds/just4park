"""Validate and transactionally import the reviewed pricing policy into parking_tariffs.

Dry-run is the default. The policy itself carries ``rds_write: false`` and is
never allowed to write RDS until a separately approved manifest opens the gate.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.public_lots_service.services.tariff_repository import upsert_tariff
from services.shared.models import ParkingTariff, PublicLot

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / "reports/audits/pricing_policy_v2_94_rds_change_set.json"
SOURCE_URL = "https://www.ahuzot.co.il/Parking/"


@dataclass(frozen=True)
class PolicyRecord:
    """One lot's record of the pricing policy: the lot, its Hebrew pricing label, the source link,
    the rules, the source text and a fingerprint.
    """

    lot_id: str
    pricing_label_he: str
    source_url: str
    rules: list[dict[str, object]]
    raw_source_text: str
    fingerprint: str


@dataclass(frozen=True)
class PolicyBatch:
    """A prepared import of the whole policy: a batch id derived from the file's checksum, the
    checksum, whether writing is approved, and the records.
    """

    batch_id: str
    source_sha256: str
    apply_allowed: bool
    records: tuple[PolicyRecord, ...]


def prepare_policy_batch(payload: dict[str, Any], *, source_bytes: bytes) -> PolicyBatch:
    """Validate the policy file and build the batch: it must have exactly 94 records and stay
    approval-gated (writing is allowed only for an approved manifest with rds_write true), and a
    batch id is derived from the file's SHA-256.
    """
    rows = payload.get("records")
    if payload.get("records_count") != 94 or not isinstance(rows, list) or len(rows) != 94:
        raise ValueError("policy must contain exactly 94 records")
    approved = payload.get("rds_write") is True and payload.get("approval_required") is False
    if not approved and (
        payload.get("rds_write") is not False or payload.get("approval_required") is not True
    ):
        raise ValueError("policy must remain approval-gated")
    source_sha = hashlib.sha256(source_bytes).hexdigest()
    batch_id = hashlib.sha256(f"pricing_policy_v2:{source_sha}".encode()).hexdigest()[:32]
    seen: set[str] = set()
    prepared: list[PolicyRecord] = []
    for item in rows:
        lot_id = item.get("lot_id")
        if not isinstance(lot_id, str) or lot_id in seen:
            raise ValueError(f"invalid or duplicate lot_id: {lot_id!r}")
        seen.add(lot_id)
        rules = item.get("rules")
        schedule = item.get("weekly_entry_schedule")
        if not isinstance(rules, dict) or not isinstance(schedule, dict):
            raise ValueError(f"{lot_id}: rules and schedule are required")
        if set(schedule) != {"sun", "mon", "tue", "wed", "thu", "fri", "sat"}:
            raise ValueError(f"{lot_id}: weekly schedule is incomplete")
        if any(not isinstance(windows, list) or not windows for windows in schedule.values()):
            raise ValueError(f"{lot_id}: weekly schedule has an empty day")
        label = item.get("pricing_label_he")
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"{lot_id}: pricing label is required")
        packed = {
            "type": "pricing_policy_v2",
            "policy_rules": rules,
            "policy_schedule": schedule,
            "pricing_label_he": label,
            "batch_id": batch_id,
        }
        raw = json.dumps(
            {"batch_id": batch_id, "source_record": item},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        # The existing repository computes the canonical fingerprint during upsert.
        prepared.append(PolicyRecord(lot_id, label, SOURCE_URL, [packed], raw, ""))
    return PolicyBatch(batch_id, source_sha, approved, tuple(prepared))


async def preview(batch: PolicyBatch, factory: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
    """Report what an import would do, without writing: which of the policy's lots exist and which
    of their tariffs are already stored.
    """
    async with factory() as session, session.begin():
        lots = set(
            (
                await session.scalars(
                    select(PublicLot.id).where(PublicLot.id.in_([r.lot_id for r in batch.records]))
                )
            ).all()
        )
        existing = list(
            (
                await session.scalars(
                    select(ParkingTariff).where(
                        ParkingTariff.lot_id.in_([r.lot_id for r in batch.records]),
                        ParkingTariff.source_name.like("Pricing policy v2%"),
                    )
                )
            ).all()
        )
        return {
            "batch_id": batch.batch_id,
            "records_provided": len(batch.records),
            "records_to_insert": len(lots)
            - sum(1 for r in batch.records if any(e.lot_id == r.lot_id for e in existing)),
            "records_to_update": 0,
            "missing_lot_ids": sorted({r.lot_id for r in batch.records} - lots),
            "existing_policy_records_preserved": len(existing),
            "pango_records": sum(r.pricing_label_he == "פנגו" for r in batch.records),
            "apply_allowed": batch.apply_allowed,
            "write_attempted": False,
        }


async def apply(batch: PolicyBatch, factory: async_sessionmaker[AsyncSession]) -> int:
    """Write the policy as tariff records in one transaction (a record already stored is not
    duplicated), and return how many were inserted. Refused while the approval gate is closed.
    """
    if not batch.apply_allowed:
        raise RuntimeError("approval gate is closed; policy import is blocked")
    inserted = 0
    async with factory() as session, session.begin():
        for record in batch.records:
            before = await session.scalar(
                select(ParkingTariff.id).where(
                    ParkingTariff.lot_id == record.lot_id,
                    ParkingTariff.source_name == f"Pricing policy v2 · {record.pricing_label_he}",
                )
            )
            await upsert_tariff(
                session,
                lot_id=record.lot_id,
                source_name=f"Pricing policy v2 · {record.pricing_label_he}",
                source_url=record.source_url,
                effective_from=None,
                effective_until=None,
                verification_status="unverified",
                raw_source_text=record.raw_source_text,
                rules=record.rules,
                discount_conditions=[],
                collected_at=datetime.now(UTC),
            )
            inserted += before is None
    return inserted


async def change_batch_status(
    batch_id: str, status_from: str, status_to: str, factory: async_sessionmaker[AsyncSession]
) -> int:
    """Change the verification status of all tariffs of a policy batch from one status to another,
    and return how many changed.
    """
    async with factory() as session, session.begin():
        result = await session.execute(
            update(ParkingTariff)
            .where(
                ParkingTariff.source_name.like("Pricing policy v2%"),
                ParkingTariff.raw_source_text.contains(batch_id),
                ParkingTariff.verification_status == status_from,
            )
            .values(verification_status=status_to)
        )
        return int(result.rowcount or 0)


async def rollback(batch_id: str, factory: async_sessionmaker[AsyncSession]) -> int:
    """Reversibly retire only this policy batch; historical rows are untouched."""
    return await change_batch_status(batch_id, "unverified", "retired", factory)


def main() -> None:
    """Command-line entry: reads the policy file and prepares the batch. By default it only
    previews against the test database; `--apply` writes, and only when the approval gate is
    open.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--target", choices=("test", "rds"), default="test")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    batch = prepare_policy_batch(
        json.loads(args.input.read_text()), source_bytes=args.input.read_bytes()
    )
    if args.apply:
        if not batch.apply_allowed:
            raise RuntimeError(
                "approval gate is closed; use an owner-approved manifest with rds_write=true"
            )
    if args.target == "test":
        url = os.environ.get("TEST_DATABASE_URL")
        if not url:
            raise RuntimeError("TEST_DATABASE_URL is required for an isolated dry-run")
    else:
        username, password = os.environ.get("PGUSER"), os.environ.get("PGPASSWORD")
        if not username or not password:
            raise RuntimeError("RDS dry-run requires PGUSER and PGPASSWORD via asm-exec")
        url = URL.create(
            "postgresql+asyncpg",
            username=username,
            password=password,
            host="just4park-dev.ccay0xhcdaic.us-east-1.rds.amazonaws.com",
            port=5432,
            database="just4park",
            query={"ssl": "require"},
        )

    async def run() -> None:
        """Connect to the chosen database and either apply the batch or print its preview."""
        engine = create_async_engine(url)
        try:
            factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            if args.apply:
                print(
                    json.dumps(
                        {
                            "batch_id": batch.batch_id,
                            "inserted": await apply(batch, factory),
                            "mode": "apply",
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
            else:
                print(json.dumps(await preview(batch, factory), ensure_ascii=False, indent=2))
        finally:
            await engine.dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
