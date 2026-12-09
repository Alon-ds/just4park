"""Create a field-allowlisted parking analytics export and verify it in S3.

This is deliberately not a pg_dump: user, identity, appeal, auth, payment, and
operator fields are excluded by construction.
"""

from __future__ import annotations

import asyncio
import csv
import gzip
import hashlib
import io
import json
import os
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from services.shared.aws_s3_session import create_s3_client
from services.shared.config import settings

TABLE_FIELDS: dict[str, tuple[str, ...]] = {
    "public_lots": (
        "id",
        "source_id",
        "name",
        "lat",
        "lon",
        "status",
        "city",
        "tariff_day",
        "tariff_night",
        "capacity",
        "address",
        "tariff_daily",
        "tariff_notes",
        "opening_hours",
        "tariff_day_text",
        "tariff_night_text",
        "tariff_daily_text",
    ),
    "occupancy_snapshots": (
        "lot_id",
        "observed_at",
        "fetched_at",
        "status",
        "confidence",
        "source",
        "free_spots",
        "collection_cycle_id",
    ),
    "lot_stats": ("lot_id", "day_of_week", "hour", "avg_occupancy", "sample_count"),
    "parking_tariffs": (
        "lot_id",
        "version",
        "source_fingerprint",
        "source_name",
        "source_url",
        "raw_source_text",
        "collected_at",
        "verified_at",
        "effective_from",
        "effective_until",
        "verification_status",
        "rules",
        "discount_conditions",
    ),
}


def _csv_bytes(fields: tuple[str, ...], rows: list[dict[str, Any]]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="raise")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _json_cell(row.get(key)) for key in fields})
    return output.getvalue().encode("utf-8")


def _json_cell(value: Any) -> Any:
    if isinstance(value, dict | list):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return value.isoformat() if hasattr(value, "isoformat") else value


async def _export() -> tuple[bytes, dict[str, Any]]:
    engine = create_async_engine(settings.DATABASE_URL)
    try:
        async with engine.connect() as connection:
            async with connection.begin():
                await connection.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                )
                present: dict[str, set[str]] = {}
                for table in TABLE_FIELDS:
                    result = await connection.execute(
                        text(
                            "SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=:table"
                        ),
                        {"table": table},
                    )
                    present[table] = {row[0] for row in result}
                fields_by_table = {
                    table: tuple(field for field in fields if field in present[table])
                    for table, fields in TABLE_FIELDS.items()
                }
                missing_required = {
                    table: sorted(set(fields) - present[table])
                    for table, fields in TABLE_FIELDS.items()
                    if table not in {"occupancy_snapshots", "parking_tariffs"}
                    and set(fields) - present[table]
                }
                if missing_required:
                    raise RuntimeError(
                        f"Required parking analytics schema fields are missing: {missing_required}"
                    )

                archive = io.BytesIO()
                tables: dict[str, dict[str, Any]] = {}
                with tarfile.open(fileobj=archive, mode="w:gz", compresslevel=6) as tar:
                    for table, fields in fields_by_table.items():
                        if not fields or not present[table]:
                            tables[table] = {"fields": [], "rows": 0, "sha256": None}
                            continue
                        query = text(
                            f"SELECT {', '.join(chr(34) + name + chr(34) for name in fields)} "
                            f"FROM public.\"{table}\" ORDER BY 1"
                        )
                        result = await connection.execute(query)
                        rows = [dict(zip(fields, row, strict=True)) for row in result]
                        csv_data = _csv_bytes(fields, rows)
                        compressed = gzip.compress(csv_data, mtime=0)
                        info = tarfile.TarInfo(f"{table}.csv.gz")
                        info.size = len(compressed)
                        info.mode = 0o600
                        tar.addfile(info, io.BytesIO(compressed))
                        tables[table] = {
                            "fields": list(fields),
                            "rows": len(rows),
                            "sha256": hashlib.sha256(compressed).hexdigest(),
                            "uncompressed_csv_sha256": hashlib.sha256(csv_data).hexdigest(),
                        }
                    manifest = {
                        "format": "just4park-parking-analytics-allowlist-v1",
                        "generated_at": datetime.now(UTC).isoformat(),
                        "source_database": "just4park",
                        "source_revision": os.getenv("JUST4PARK_SOURCE_REVISION", "unknown"),
                        "tables": tables,
                        "excluded_categories": [
                            "users",
                            "personal_information",
                            "appeals",
                            "appeal_documents",
                            "authentication",
                            "bookings",
                            "payments",
                            "trips",
                            "operator_assignments",
                            "gate_events",
                            "raw_records",
                            "full_database_dump",
                        ],
                    }
                    manifest_data = json.dumps(manifest, sort_keys=True, indent=2).encode("utf-8")
                    manifest_info = tarfile.TarInfo("manifest.json")
                    manifest_info.size = len(manifest_data)
                    manifest_info.mode = 0o600
                    tar.addfile(manifest_info, io.BytesIO(manifest_data))
                return archive.getvalue(), manifest
    finally:
        await engine.dispose()


async def main() -> None:
    data, manifest = await _export()
    digest = hashlib.sha256(data).hexdigest()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    key = f"parking-analytics/backups/parking-analytics-{stamp}-{digest[:12]}.tar.gz"
    local_root = Path(
        os.getenv("J4P_PARKING_BACKUP_DIR", str(Path.home() / ".just4park-backups/checkpoint-10"))
    )
    local_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(local_root, 0o700)
    local_path = local_root / Path(key).name
    local_path.write_bytes(data)
    os.chmod(local_path, 0o600)

    client = create_s3_client(region=settings.AWS_REGION)
    response = client.put_object(
        Bucket=settings.S3_BACKUP_BUCKET or "just4park-backups-prod",
        Key=key,
        Body=data,
        ContentType="application/gzip",
        ServerSideEncryption="AES256",
        ChecksumAlgorithm="SHA256",
        ChecksumSHA256=__import__("base64")
        .b64encode(hashlib.sha256(data).digest())
        .decode("ascii"),
        Metadata={"sha256": digest, "format": "parking-analytics-allowlist-v1"},
    )
    version_id = response.get("VersionId")
    if not version_id:
        raise RuntimeError("S3 backup bucket did not return an object version")
    bucket = settings.S3_BACKUP_BUCKET or "just4park-backups-prod"
    downloaded = client.get_object(Bucket=bucket, Key=key, VersionId=version_id)
    try:
        remote_digest = hashlib.sha256(downloaded["Body"].read()).hexdigest()
    finally:
        downloaded["Body"].close()
    if remote_digest != digest:
        raise RuntimeError("S3 parking analytics backup readback checksum mismatch")
    print(
        json.dumps(
            {
                "bucket": bucket,
                "key": key,
                "version_id": version_id,
                "size_bytes": len(data),
                "sha256": digest,
                "readback_sha256": remote_digest,
                "local_path": str(local_path),
                "tables": manifest["tables"],
                "credential_provider": "assume-role",
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
