"""Stage or import one-hour estimate profiles without overwriting tariff rules.

Dry-run is the default. Every profile is stored as unverified evidence in the
existing versioned parking_tariffs table. The calculator can use it only as a
one-hour estimate fallback; it is not a tariff rule for longer stays.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select, update
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.public_lots_service.services.tariff_repository import _fingerprint, upsert_tariff
from services.shared.models import ParkingTariff, PublicLot

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / "reports/audits/tariff_hourly_estimates_94_2026-12-11.json"
SOURCE_NAME = "Manual hourly estimate grid"
SOURCE_CURRENCY = "ILS"
SOURCE_TIMEZONE = "Asia/Jerusalem"
RULE_TYPE = "hourly_estimate_grid"
DEFAULT_SOURCE_URL = "https://gisn.tel-aviv.gov.il/GisOpenData/service.asmx/GetLayer?layerCode=970&layerWhere=&projection=&xmax=&xmin=&ymax=&ymin="
MAX_RECORDS = 1000


@dataclass(frozen=True)
class EstimateRecord:
    """One lot's hourly price estimate: the lot, its name and source link, the price in agorot for
    each of the 24 hours (or None), how it was estimated, its limitations, the source text, the
    rules and a fingerprint.
    """

    lot_id: str
    name: str
    source_url: str
    amounts_agorot_by_local_hour: tuple[int | None, ...]
    estimate_method: str
    limitations: tuple[str, ...]
    raw_source_text: str
    rules: list[dict[str, object]]
    fingerprint: str


@dataclass(frozen=True)
class EstimateBatch:
    """A prepared import of hourly estimates: a batch id, the input file's checksum and path,
    whether writing is approved, and the records.
    """

    batch_id: str
    source_sha256: str
    input_path: str
    apply_allowed: bool
    records: tuple[EstimateRecord, ...]


@dataclass(frozen=True)
class ImportResult:
    """The result of an import: how many records were inserted, how many already existed and were
    skipped, and the batch id.
    """

    inserted: int
    skipped_existing: int
    batch_id: str


def _hourly_rows(item: dict[str, Any]) -> list[dict[str, Any]]:
    """The list of hourly prices of an item (under either of its two accepted names); an error when
    it is missing or not a list.
    """
    rows = item.get("hourly_prices")
    if rows is None:
        rows = item.get("hourly_estimates_1h_entry")
    if rows is None:
        raise ValueError(f"{item.get('lot_id', '<unknown lot>')}: hourly prices are missing")
    if not isinstance(rows, list):
        raise ValueError(f"{item.get('lot_id', '<unknown lot>')}: hourly prices must be a list")
    return rows


def _prepare_record(item: dict[str, Any], *, batch_id: str, source_sha256: str) -> EstimateRecord:
    """Validate one lot's hourly estimate and build its record: a valid lot id (tlv_), an https
    source, exactly the hours 0 to 23 once each with whole non-negative agorot or null, an ILS
    currency, an estimate method and at least one limitation.
    """
    lot_id = item.get("lot_id")
    if not isinstance(lot_id, str) or not lot_id.startswith("tlv_") or len(lot_id) > 64:
        raise ValueError("every hourly estimate requires a valid tlv_ lot ID")
    source_url = item.get("source_url") or DEFAULT_SOURCE_URL
    parsed_url = urlsplit(source_url)
    if parsed_url.scheme != "https" or not parsed_url.hostname:
        raise ValueError(f"{lot_id}: source URL must use HTTPS")

    rows = _hourly_rows(item)
    hours: dict[int, int | None] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{lot_id}: each hourly price must be an object")
        hour = row.get("hour", row.get("local_hour"))
        amount = row.get("amount_agorot")
        if not isinstance(hour, int) or isinstance(hour, bool) or not 0 <= hour <= 23:
            raise ValueError(f"{lot_id}: hours 0 through 23 exactly once")
        if hour in hours:
            raise ValueError(f"{lot_id}: hours 0 through 23 exactly once")
        if amount is not None and (
            not isinstance(amount, int) or isinstance(amount, bool) or amount < 0
        ):
            raise ValueError(f"{lot_id}: prices must be nonnegative integer agorot or null")
        currency = row.get("currency", SOURCE_CURRENCY)
        status = row.get("calculation_status", row.get("status", "estimated"))
        if currency != SOURCE_CURRENCY or status != "estimated":
            raise ValueError(f"{lot_id}: hourly profiles must be ILS estimates")
        hours[hour] = amount
    if set(hours) != set(range(24)):
        raise ValueError(f"{lot_id}: hours 0 through 23 exactly once")

    method = item.get("estimate_method") or item.get("hourly_estimate_method")
    if not isinstance(method, str) or not method.strip():
        method = "review_dataset_hourly_estimate"
    limitations_value = item.get("limitations")
    if limitations_value is None:
        limitations_value = [item.get("hourly_estimate_notice", "")]
    if isinstance(limitations_value, str):
        limitations = (limitations_value,)
    elif isinstance(limitations_value, list):
        limitations = tuple(str(value) for value in limitations_value)
    else:
        raise ValueError(f"{lot_id}: limitations must be text or a list of text")
    limitations = tuple(value for value in limitations if value.strip())
    if not limitations:
        raise ValueError(f"{lot_id}: estimate limitations are required")

    amounts = tuple(hours[hour] for hour in range(24))
    raw_source_text = json.dumps(
        {
            "batch_id": batch_id,
            "source_sha256": source_sha256,
            "estimate_method": method,
            "limitation": "One-hour estimate only; no opening hours or multi-hour billing inferred.",
            "source_record": item,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    rule: dict[str, object] = {
        "type": RULE_TYPE,
        "currency": SOURCE_CURRENCY,
        "timezone": SOURCE_TIMEZONE,
        "duration_minutes": 60,
        "amounts_agorot_by_local_hour": list(amounts),
        "status": "estimated",
        "limitations": list(limitations),
        "batch_id": batch_id,
        "source_sha256": source_sha256,
        "estimate_method": method,
    }
    discounts: list[dict[str, object]] = []
    fingerprint = _fingerprint(
        lot_id=lot_id,
        operator_id=None,
        source_name=SOURCE_NAME,
        source_url=source_url,
        raw_source_text=raw_source_text,
        effective_from=None,
        effective_until=None,
        verification_status="unverified",
        rules=[rule],
        discount_conditions=discounts,
    )
    return EstimateRecord(
        lot_id=lot_id,
        name=str(item.get("name") or lot_id),
        source_url=source_url,
        amounts_agorot_by_local_hour=amounts,
        estimate_method=method,
        limitations=limitations,
        raw_source_text=raw_source_text,
        rules=[rule],
        fingerprint=fingerprint,
    )


def prepare_estimate_batch(
    payload: dict[str, Any],
    *,
    source_bytes: bytes,
    expected_count: int | None = 94,
    input_path: str = "",
) -> EstimateBatch:
    """Validate identities, currency, status and a complete 24-hour grid."""
    if not isinstance(payload, dict):
        raise ValueError("hourly estimate dataset must be an object")
    if payload.get("currency", SOURCE_CURRENCY) != SOURCE_CURRENCY:
        raise ValueError("hourly estimate dataset currency must be ILS")
    if payload.get("timezone", SOURCE_TIMEZONE) != SOURCE_TIMEZONE:
        raise ValueError("hourly estimate dataset timezone must be Asia/Jerusalem")
    rows = payload.get("records")
    if not isinstance(rows, list) or (
        rows
        and not any(
            isinstance(item, dict)
            and ("hourly_prices" in item or "hourly_estimates_1h_entry" in item)
            for item in rows
        )
    ):
        rows = payload.get("lots")
    if not isinstance(rows, list) or not rows:
        raise ValueError("hourly estimate dataset has no records")
    if expected_count is not None and len(rows) != expected_count:
        raise ValueError(f"expected {expected_count} records; found {len(rows)}")
    source_sha256 = hashlib.sha256(source_bytes).hexdigest()
    batch_id = hashlib.sha256(f"{SOURCE_NAME}:{source_sha256}".encode()).hexdigest()[:32]
    allowed = payload.get("apply_allowed", payload.get("import_allowed", False))
    if not isinstance(allowed, bool):
        raise ValueError("apply_allowed/import_allowed must be boolean")
    prepared: list[EstimateRecord] = []
    seen: set[str] = set()
    for item in rows:
        if not isinstance(item, dict):
            raise ValueError("every lot record must be an object")
        record = _prepare_record(item, batch_id=batch_id, source_sha256=source_sha256)
        if record.lot_id in seen:
            raise ValueError(f"duplicate lot ID: {record.lot_id}")
        seen.add(record.lot_id)
        prepared.append(record)
    return EstimateBatch(
        batch_id=batch_id,
        source_sha256=source_sha256,
        input_path=input_path,
        apply_allowed=allowed,
        records=tuple(prepared),
    )


def load_estimate_batch(path: Path = DEFAULT_INPUT) -> EstimateBatch:
    """Read the estimates file and build its batch; the file must contain exactly 94 lots."""
    source_bytes = path.read_bytes()
    payload = json.loads(source_bytes)
    return prepare_estimate_batch(
        payload,
        source_bytes=source_bytes,
        expected_count=94,
        input_path=str(path),
    )


def _validate_database_connection(connection, *, target: str) -> dict[str, Any]:
    """Fail closed unless the DB matches the explicitly selected target."""
    from sqlalchemy import text

    url = _target_database_url(target)
    row = connection.execute(
        text(
            """SELECT current_database(), current_user, inet_server_addr()::text,
                      inet_server_port(), role.rolsuper,
                      pg_get_userbyid(database.datdba)
               FROM pg_database AS database
               JOIN pg_roles AS role ON role.rolname = current_user
               WHERE database.datname = current_database()"""
        )
    ).one()
    database, user, server, port, superuser, owner = row
    revision = None
    if connection.execute(text("SELECT to_regclass('public.alembic_version')")).scalar_one():
        revision = connection.execute(
            text(
                "SELECT string_agg(version_num, ',' ORDER BY version_num) FROM public.alembic_version"
            )
        ).scalar_one()
    if target == "rds":
        if (
            url.host != "just4park-dev.ccay0xhcdaic.us-east-1.rds.amazonaws.com"
            or url.database != "just4park"
            or database != "just4park"
            or port != 5432
        ):
            raise RuntimeError("RDS target guard rejected a nonmatching host, database, or port")
    elif target == "ci":
        from tests.database_safety import validate_database_identity, validate_test_database_url

        if (
            os.environ.get("CI", "").lower() != "true"
            or os.environ.get("JUST4PARK_DATABASE_CLASS") != "ci"
            or os.environ.get("JUST4PARK_ALLOW_DESTRUCTIVE_TESTS") != "just4park_test"
        ):
            raise RuntimeError("ci target requires CI, JUST4PARK_DATABASE_CLASS=ci and approval")
        validate_test_database_url(
            url,
            environment="ci",
            approved_database=os.environ.get("JUST4PARK_ALLOW_DESTRUCTIVE_TESTS"),
            ci=True,
        )
        validate_database_identity(
            expected_database=url.database or "",
            expected_user=url.username or "",
            actual_database=database,
            actual_user=user,
        )
    elif target == "test":
        from scripts.db.database_target_guard import (
            MigrationTarget,
            current_git_branch,
            expected_source_revision,
            inspect_compose_postgres,
            validate_test_target,
        )
        from tests.database_safety import validate_database_identity, validate_test_database_url

        if (
            os.environ.get("JUST4PARK_DATABASE_CLASS") != "test"
            or os.environ.get("JUST4PARK_ALLOW_DESTRUCTIVE_TESTS") != "just4park_test"
        ):
            raise RuntimeError("test target requires explicit approval for just4park_test")
        validate_test_database_url(
            url,
            environment="test",
            approved_database=os.environ.get("JUST4PARK_ALLOW_DESTRUCTIVE_TESTS"),
            ci=False,
        )
        validate_database_identity(
            expected_database=url.database or "",
            expected_user=url.username or "",
            actual_database=database,
            actual_user=user,
        )
        target_record = MigrationTarget(
            environment="test",
            url_host=url.host or "",
            url_port=url.port,
            url_database=url.database or "",
            url_username=url.username or "",
            database_name=database,
            database_user=user,
            server_address=server or "",
            server_port=port,
            git_revision=expected_source_revision(ROOT),
            schema_revision=revision,
            known_schema_revisions=frozenset(),
            compose=inspect_compose_postgres(),
            git_branch=current_git_branch(ROOT),
            is_superuser=superuser,
            database_owner=owner,
        )
        validate_test_target(
            target_record,
            repository_root=ROOT,
            approved_database="just4park_test",
            ci=False,
        )
    else:
        raise ValueError("target must be 'test', 'ci' or 'rds'")
    if (
        connection.execute(text("SELECT to_regclass('public.parking_tariffs')")).scalar_one()
        is None
    ):
        raise RuntimeError("parking_tariffs table is missing")
    return {
        "database": database,
        "user": user,
        "server_address": server,
        "port": port,
        "schema_revision": revision,
    }


def _default_test_target() -> str:
    """Use the CI disposable database inside GitHub Actions, the local Compose test stack otherwise."""
    return "ci" if os.environ.get("CI", "").lower() == "true" else "test"


def _target_database_url(target: str) -> URL:
    """The database address of the chosen target: the test database from the environment, or for
    "rds" a read-only dry-run connection whose credentials come from the environment. Missing
    settings are an error.
    """
    if target in {"test", "ci"}:
        database_url = os.environ.get("TEST_DATABASE_URL", "")
        if not database_url:
            raise RuntimeError("TEST_DATABASE_URL is not configured")
        return make_url(database_url)
    if target == "rds":
        username, password = os.environ.get("PGUSER"), os.environ.get("PGPASSWORD")
        if not username or not password:
            raise RuntimeError("RDS dry-run requires PGUSER and PGPASSWORD via asm-exec")
        return URL.create(
            "postgresql+asyncpg",
            username=username,
            password=password,
            host="just4park-dev.ccay0xhcdaic.us-east-1.rds.amazonaws.com",
            port=5432,
            database="just4park",
            query={"ssl": "require"},
        )
    raise ValueError("target must be 'test' or 'rds'")


def _target_engine(target: str):
    """Create the database engine of the chosen target."""
    return create_async_engine(
        _target_database_url(target),
        pool_pre_ping=True,
    )


async def preview_batch(
    batch: EstimateBatch,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    target: str,
) -> dict[str, Any]:
    """Report, in a read-only transaction, what an import would do: how many records would be
    inserted or skipped (same fingerprint), lots that do not exist, verified tariffs that would
    be kept, and conflicts. Nothing is written.
    """
    async with session_factory() as session:
        async with session.begin():
            from sqlalchemy import text

            await session.execute(text("SET TRANSACTION READ ONLY"))
            identity = await session.run_sync(_validate_database_connection, target=target)
            ids = [record.lot_id for record in batch.records]
            lot_ids = set(
                (await session.scalars(select(PublicLot.id).where(PublicLot.id.in_(ids)))).all()
            )
            records = list(
                (
                    await session.scalars(
                        select(ParkingTariff).where(ParkingTariff.lot_id.in_(ids))
                    )
                ).all()
            )
            existing_fingerprints = {record.source_fingerprint for record in records}
            inserted = [
                record
                for record in batch.records
                if record.fingerprint not in existing_fingerprints
            ]
            unmatched = sorted(set(ids) - lot_ids)
            verified_lots = {
                record.lot_id for record in records if record.verification_status == "verified"
            }
            unverified_lots = {
                record.lot_id for record in records if record.verification_status == "unverified"
            }
            current_version_conflicts = sorted(set(ids) & unverified_lots)
            existing_by_status = Counter(record.verification_status for record in records)
            report = {
                "batch_id": batch.batch_id,
                "source_sha256": batch.source_sha256,
                "input_path": batch.input_path,
                "target": target,
                "database_identity": identity,
                "records_provided": len(batch.records),
                "records_to_insert": sum(record.lot_id in lot_ids for record in inserted),
                "records_to_update": 0,
                "records_to_skip_existing_fingerprint": len(batch.records) - len(inserted),
                "records_with_missing_lot_id": unmatched,
                "existing_verified_records_preserved": len(verified_lots),
                "existing_tariff_records_by_status": dict(sorted(existing_by_status.items())),
                "lots_with_other_unverified_evidence": current_version_conflicts,
                "conflicts": [
                    {
                        "lot_id": lot_id,
                        "reason": "existing unverified tariff evidence retained; estimate grid is fallback only",
                    }
                    for lot_id in current_version_conflicts
                ],
                "apply_allowed": batch.apply_allowed,
                "write_attempted": False,
            }
        return report


async def apply_batch(
    batch: EstimateBatch,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    target: str = _default_test_target(),
) -> ImportResult:
    """Write the estimates as unverified tariff versions in one transaction, skipping records
    already stored, and return the counts. Refused when the file does not allow writing, and not
    allowed against RDS.
    """
    if not batch.apply_allowed:
        raise RuntimeError("apply_allowed is false; import is blocked")
    if session_factory is None:
        if target == "rds":
            raise RuntimeError(
                "live RDS writes must be run by the database owner after plan approval"
            )
        engine = _target_engine(target)
        session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    else:
        engine = None
    inserted = skipped = 0
    try:
        async with session_factory() as session, session.begin():
            await session.run_sync(_validate_database_connection, target=target)
            lot_ids = set(
                (
                    await session.scalars(
                        select(PublicLot.id).where(
                            PublicLot.id.in_([record.lot_id for record in batch.records])
                        )
                    )
                ).all()
            )
            missing = sorted({record.lot_id for record in batch.records} - lot_ids)
            if missing:
                raise ValueError(f"lot IDs do not exist in target database: {missing}")
            for record in batch.records:
                previous = await session.scalar(
                    select(ParkingTariff.id).where(
                        ParkingTariff.lot_id == record.lot_id,
                        ParkingTariff.source_fingerprint == record.fingerprint,
                    )
                )
                await upsert_tariff(
                    session,
                    lot_id=record.lot_id,
                    source_name=SOURCE_NAME,
                    source_url=record.source_url,
                    effective_from=None,
                    effective_until=None,
                    verification_status="unverified",
                    raw_source_text=record.raw_source_text,
                    rules=record.rules,
                    discount_conditions=[],
                    collected_at=datetime.now(UTC),
                )
                if previous is None:
                    inserted += 1
                else:
                    skipped += 1
        return ImportResult(inserted, skipped, batch.batch_id)
    finally:
        if engine is not None:
            await engine.dispose()


async def _change_batch_status(
    batch_id: str,
    status_from: str,
    status_to: str,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None,
    target: str,
) -> int:
    """Change the status of all the tariffs of a batch from one status to another (not allowed
    against RDS) and return how many changed.
    """
    if session_factory is None:
        if target == "rds":
            raise RuntimeError(
                "live RDS writes must be run by the database owner after plan approval"
            )
        engine = _target_engine(target)
        session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    else:
        engine = None
    try:
        async with session_factory() as session, session.begin():
            await session.run_sync(_validate_database_connection, target=target)
            result = await session.execute(
                update(ParkingTariff)
                .where(
                    ParkingTariff.source_name == SOURCE_NAME,
                    ParkingTariff.raw_source_text.contains(batch_id),
                    ParkingTariff.verification_status == status_from,
                )
                .values(verification_status=status_to)
            )
            return int(result.rowcount or 0)
    finally:
        if engine is not None:
            await engine.dispose()


async def retire_batch(
    batch_id: str, *, session_factory=None, target: str = _default_test_target()
) -> int:
    """Mark the unverified tariffs of a batch as retired; history is kept."""
    return await _change_batch_status(
        batch_id, "unverified", "retired", session_factory=session_factory, target=target
    )


async def restore_batch(
    batch_id: str, *, session_factory=None, target: str = _default_test_target()
) -> int:
    """Return the retired tariffs of a batch to unverified."""
    return await _change_batch_status(
        batch_id, "retired", "unverified", session_factory=session_factory, target=target
    )


async def _run(args: argparse.Namespace) -> None:
    """Run the requested action: preview (default), retire or restore a batch, or apply. Writing is
    refused unless the input file allows it.
    """
    batch = load_estimate_batch(args.input)
    if args.apply and not batch.apply_allowed:
        raise RuntimeError("apply_allowed is false; import is blocked")
    if args.action == "retire":
        print(json.dumps({"retired": await retire_batch(args.batch_id, target=args.target)}))
        return
    if args.action == "restore":
        print(json.dumps({"restored": await restore_batch(args.batch_id, target=args.target)}))
        return

    engine = _target_engine(args.target)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        if args.apply:
            result = await apply_batch(batch, session_factory=factory, target=args.target)
            print(
                json.dumps(
                    {
                        "batch_id": result.batch_id,
                        "inserted": result.inserted,
                        "skipped_existing": result.skipped_existing,
                        "mode": "apply",
                    },
                    ensure_ascii=False,
                )
            )
        else:
            report = await preview_batch(batch, session_factory=factory, target=args.target)
            if args.report_json:
                args.report_json.parent.mkdir(parents=True, exist_ok=True)
                args.report_json.write_text(
                    json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        await engine.dispose()


def main() -> None:
    """Command-line entry: the input file, the target (test or rds), `--apply`, the action and the
    batch id.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--target", choices=("test", "rds"), default="test")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write only when input explicitly has apply_allowed=true",
    )
    parser.add_argument("--action", choices=("preview", "retire", "restore"), default="preview")
    parser.add_argument("--batch-id", help="deterministic batch ID for retire/restore")
    parser.add_argument("--report-json", type=Path, help="write the read-only dry-run report")
    args = parser.parse_args()
    if args.action in {"retire", "restore"} and not args.batch_id:
        parser.error("--batch-id is required for retire/restore")
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
