"""Import only the audited legacy S3 GIS tariff observations.

The source object must be downloaded separately and supplied by local path.
This program never calls GIS or S3. Dry-run is the default.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import gzip
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from scripts.data_import.import_gis_tariffs import (
    GIS_LAYER_URL,
    SOURCE_NAME,
    SourceObservation,
    _observations,
)
from services.public_lots_service.services.gis_client import GISLotRaw
from services.public_lots_service.services.tariff_repository import (
    _fingerprint,
    upsert_operator,
    upsert_tariff,
)
from services.shared.config import settings
from services.shared.models import ParkingTariff, TariffImportBatch

ROOT = Path(__file__).resolve().parents[2]
RECONCILIATION_CSV = (
    ROOT / "reports/audits/search_v3_1_pricing_import_reconciliation_2026-12-10.csv"
)
SOURCE_BUCKET = "just4park-data-prod"
SOURCE_KEY = "raw/gis/year=2026/month=12/day=10/collection_cycle_id=ed44a992-a780-4578-b27f-c149dbe300ac.json.gz"
SOURCE_VERSION_ID = "hT8EsLrCCZvXdct4W55BJkelIgvq3DRC"
SOURCE_SHA256 = "42b1370c97454a0447253f0685ce534e6909024e836f5ef7c6aa59c22825988c"
COLLECTION_CYCLE_ID = "ed44a992-a780-4578-b27f-c149dbe300ac"
COLLECTED_AT = datetime.fromisoformat("2026-12-10T07:05:39.437218+00:00")
_BATCH_NAMESPACE = UUID("6d4a497d-c6e4-4b80-9ab9-8ff6cce63720")


def validate_fingerprint_allowlist(actual: dict[str, str], allowed: dict[str, str]) -> None:
    """Check that the lots and the tariff fingerprints in the source file are exactly the approved
    ones; any unexpected or missing lot or fingerprint is an error.
    """
    unexpected_lots = set(actual) - set(allowed)
    missing_lots = set(allowed) - set(actual)
    if unexpected_lots:
        raise ValueError(f"unexpected lot IDs: {sorted(unexpected_lots)}")
    if missing_lots:
        raise ValueError(f"missing allowlisted lot IDs: {sorted(missing_lots)}")
    unexpected = [
        lot_id for lot_id, fingerprint in actual.items() if allowed[lot_id] != fingerprint
    ]
    if unexpected:
        raise ValueError(f"unexpected tariff fingerprint for lot IDs: {sorted(unexpected)}")


def load_allowlist(path: Path = RECONCILIATION_CSV) -> dict[str, str]:
    """Read the approved list of 29 lots and their SHA-256 tariff fingerprints from the
    reconciliation CSV.
    """
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    result = {f"tlv_{row['lot_id']}": row["legacy_proposed_fingerprint"] for row in rows}
    if len(rows) != 29 or len(result) != 29 or any(len(value) != 64 for value in result.values()):
        raise ValueError(
            "reconciliation allowlist must contain exactly 29 unique SHA-256 fingerprints"
        )
    return result


def _digest(data: bytes) -> str:
    """SHA-256 checksum of the bytes as hex."""
    return hashlib.sha256(data).hexdigest()


def load_source_observations(
    path: Path,
    *,
    version_id: str,
    allowlist: dict[str, str],
) -> tuple[list[SourceObservation], str, datetime]:
    """Read the legacy tariff file from a local path. Its S3 version id and checksum must equal the
    audited ones. Returns the observations that are on the approved list.
    """
    if version_id != SOURCE_VERSION_ID:
        raise ValueError("S3 object VersionId does not match the verified legacy version")
    compressed = path.read_bytes()
    digest = _digest(compressed)
    if digest != SOURCE_SHA256:
        raise ValueError("legacy S3 object SHA-256 does not match the verified checksum")
    try:
        payload = json.loads(gzip.decompress(compressed))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("legacy source is not a valid gzip JSON archive") from exc
    if payload.get("collection_cycle_id") != COLLECTION_CYCLE_ID:
        raise ValueError("legacy source collection cycle does not match the approved cycle")
    collected_at = datetime.fromisoformat(str(payload.get("fetched_at", "")))
    if collected_at.tzinfo is None or collected_at.astimezone(UTC) != COLLECTED_AT:
        raise ValueError("legacy source collection timestamp does not match the audited timestamp")
    records = payload.get("records")
    if not isinstance(records, list):
        raise ValueError("legacy source archive has no records array")
    parsed: list[GISLotRaw] = []
    for source in records:
        if not isinstance(source, dict) or not source.get("lot_id"):
            raise ValueError("legacy source contains a malformed record")
        record = dict(source)
        from services.shared.models import LotStatus

        record["status"] = LotStatus(record["status"])
        parsed.append(GISLotRaw(**record))
    observations = _observations(parsed)
    actual: dict[str, str] = {}
    for observation in observations:
        actual[observation.lot_id] = _fingerprint(
            lot_id=observation.lot_id,
            operator_id=observation.operator[0],
            source_name=SOURCE_NAME,
            source_url=GIS_LAYER_URL,
            raw_source_text=observation.raw_source_text,
            effective_from=None,
            effective_until=None,
            verification_status="unverified",
            rules=list(observation.normalized.rules),
            discount_conditions=list(observation.normalized.discount_conditions),
        )
    selected = {lot_id: actual[lot_id] for lot_id in allowlist if lot_id in actual}
    validate_fingerprint_allowlist(selected, allowlist)
    return [item for item in observations if item.lot_id in allowlist], digest, collected_at


def _require_local_write_target() -> None:
    """Allow writing only to the guarded local development database (development class, dev
    environment, localhost, port 5433, database just4park).
    """
    url = make_url(settings.DATABASE_URL)
    if (
        os.environ.get("JUST4PARK_DATABASE_CLASS") != "development"
        or settings.ENV != "dev"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or url.port != 5433
        or url.database != "just4park"
    ):
        raise RuntimeError(
            "refusing apply: target must be the guarded local devloper PostgreSQL database"
        )


async def apply_batch(
    observations: list[SourceObservation],
    collected_at: datetime,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> tuple[UUID, int]:
    """Write the approved observations as one import batch, skipping tariffs that were already
    stored (same fingerprint), and record the batch with the fingerprints it inserted. Returns
    the batch id and the number inserted.
    """
    owned_engine = None
    if session_factory is None:
        _require_local_write_target()
        owned_engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
        session_factory = async_sessionmaker(
            owned_engine, class_=AsyncSession, expire_on_commit=False
        )
    source_fingerprints = {
        item.lot_id: _fingerprint(
            lot_id=item.lot_id,
            operator_id=item.operator[0],
            source_name=SOURCE_NAME,
            source_url=GIS_LAYER_URL,
            raw_source_text=item.raw_source_text,
            effective_from=None,
            effective_until=None,
            verification_status="unverified",
            rules=list(item.normalized.rules),
            discount_conditions=list(item.normalized.discount_conditions),
        )
        for item in observations
    }
    batch_id = uuid5(
        _BATCH_NAMESPACE, f"{SOURCE_BUCKET}/{SOURCE_KEY}/{SOURCE_VERSION_ID}/{SOURCE_SHA256}"
    )
    inserted = 0
    try:
        async with session_factory() as session, session.begin():
            existing_batch = await session.get(TariffImportBatch, batch_id)
            if existing_batch is not None:
                return batch_id, 0
            inserted_fingerprints: list[str] = []
            for observation in observations:
                prior = await session.scalar(
                    select(ParkingTariff.id).where(
                        ParkingTariff.lot_id == observation.lot_id,
                        ParkingTariff.source_fingerprint == source_fingerprints[observation.lot_id],
                    )
                )
                await upsert_operator(
                    session,
                    operator_id=observation.operator[0],
                    name=observation.operator[1],
                    website_url=observation.operator[2],
                )
                await upsert_tariff(
                    session,
                    lot_id=observation.lot_id,
                    operator_id=observation.operator[0],
                    source_name=SOURCE_NAME,
                    source_url=GIS_LAYER_URL,
                    effective_from=None,
                    effective_until=None,
                    verification_status="unverified",
                    raw_source_text=observation.raw_source_text,
                    rules=list(observation.normalized.rules),
                    discount_conditions=list(observation.normalized.discount_conditions),
                    collected_at=collected_at,
                )
                if prior is None:
                    inserted += 1
                    inserted_fingerprints.append(source_fingerprints[observation.lot_id])
            session.add(
                TariffImportBatch(
                    id=batch_id,
                    source_bucket=SOURCE_BUCKET,
                    source_key=SOURCE_KEY,
                    source_version_id=SOURCE_VERSION_ID,
                    source_sha256=SOURCE_SHA256,
                    collection_cycle_id=COLLECTION_CYCLE_ID,
                    collected_at=collected_at,
                    inserted_fingerprints=inserted_fingerprints,
                )
            )
        return batch_id, inserted
    finally:
        if owned_engine is not None:
            await owned_engine.dispose()


async def retire_batch(
    batch_id: UUID,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> int:
    """Mark an import batch and the tariff versions it inserted as retired, without deleting any
    history. Returns the number of versions retired.
    """
    owned_engine = None
    if session_factory is None:
        _require_local_write_target()
        owned_engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
        session_factory = async_sessionmaker(
            owned_engine, class_=AsyncSession, expire_on_commit=False
        )
    retired_at = datetime.now(UTC)
    try:
        async with session_factory() as session, session.begin():
            batch = await session.get(TariffImportBatch, batch_id, with_for_update=True)
            if batch is None:
                raise ValueError("tariff import batch does not exist")
            if batch.state == "retired":
                return 0
            rows = list(
                (
                    await session.scalars(
                        select(ParkingTariff)
                        .where(ParkingTariff.source_fingerprint.in_(batch.inserted_fingerprints))
                        .with_for_update()
                    )
                ).all()
            )
            if any(row.verification_status != "unverified" for row in rows):
                raise ValueError(
                    "batch contains a tariff version that is not unverified; refusing retirement"
                )
            for row in rows:
                row.verification_status = "retired"
            batch.state = "retired"
            batch.retired_at = retired_at
            return len(rows)
    finally:
        if owned_engine is not None:
            await owned_engine.dispose()


async def restore_batch(
    batch_id: UUID,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> int:
    """Restore a retired batch's own versions to unverified, without deleting history."""
    owned_engine = None
    if session_factory is None:
        _require_local_write_target()
        owned_engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
        session_factory = async_sessionmaker(
            owned_engine, class_=AsyncSession, expire_on_commit=False
        )
    try:
        async with session_factory() as session, session.begin():
            batch = await session.get(TariffImportBatch, batch_id, with_for_update=True)
            if batch is None:
                raise ValueError("tariff import batch does not exist")
            if batch.state == "applied":
                return 0
            rows = list(
                (
                    await session.scalars(
                        select(ParkingTariff)
                        .where(ParkingTariff.source_fingerprint.in_(batch.inserted_fingerprints))
                        .with_for_update()
                    )
                ).all()
            )
            if any(row.verification_status != "retired" for row in rows):
                raise ValueError(
                    "batch contains a tariff version that is not retired; refusing restoration"
                )
            for row in rows:
                row.verification_status = "unverified"
            batch.state = "applied"
            batch.retired_at = None
            return len(rows)
    finally:
        if owned_engine is not None:
            await owned_engine.dispose()


async def main_async(args: argparse.Namespace) -> None:
    """Run the requested action: retire a batch, restore a batch, or load the source, check it
    against the approved list and (with --apply) write it.
    """
    if args.retire_batch:
        count = await retire_batch(UUID(args.retire_batch))
        print(f"retired_versions={count} batch_id={args.retire_batch}")
        return
    if args.restore_batch:
        count = await restore_batch(UUID(args.restore_batch))
        print(f"restored_versions={count} batch_id={args.restore_batch}")
        return
    allowlist = load_allowlist(args.allowlist)
    if args.source is None or args.source_version_id is None:
        raise ValueError(
            "--source and --source-version-id are required for a source-pinned dry-run"
        )
    observations, digest, collected_at = load_source_observations(
        args.source,
        version_id=args.source_version_id,
        allowlist=allowlist,
    )
    print(
        f"source_bucket={SOURCE_BUCKET} source_key={SOURCE_KEY} "
        f"source_version_id={SOURCE_VERSION_ID} sha256={digest}"
    )
    print(f"collection_cycle_id={COLLECTION_CYCLE_ID} collected_at={collected_at.isoformat()}")
    print(f"allowlisted_fingerprints={len(allowlist)} verified_records={len(observations)}")
    if args.apply:
        batch_id, inserted = await apply_batch(observations, collected_at)
        print(f"mode=apply batch_id={batch_id} inserted_versions={inserted}")
    else:
        print("mode=dry-run inserted_versions=0")


def main() -> None:
    """Command-line entry. Takes the local source file and its S3 version id, the allowlist,
    `--apply`, and the retire and restore options; it writes nothing unless --apply is given.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, help="local copy of the exact compressed S3 source object"
    )
    parser.add_argument("--source-version-id", help="S3 VersionId recorded in the audit")
    parser.add_argument("--allowlist", type=Path, default=RECONCILIATION_CSV)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write the verified allowlisted batch to local dev PostgreSQL",
    )
    parser.add_argument(
        "--retire-batch", help="reversibly retire only newly inserted versions from this batch"
    )
    parser.add_argument(
        "--restore-batch", help="restore only a retired batch's versions to unverified"
    )
    asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    main()
