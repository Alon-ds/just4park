"""Bounded in-memory reader for the verified latest GIS cycle in S3."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pyarrow.parquet as pq

from services.shared.aws_s3_session import create_s3_client
from services.shared.config import settings
from services.shared.models.public_lot import LotStatus

logger = logging.getLogger(__name__)
CACHE_MAX_STALE_SECONDS = 20 * 60
MAX_CYCLE_RECORDS = 500


@dataclass(frozen=True)
class S3OccupancyState:
    """A lot's status read from the latest GIS archive cycle in S3: the status, when it was
    observed and when it was fetched.
    """

    status: LotStatus
    observed_at: datetime | None
    fetched_at: datetime


_CACHE_LOCK = asyncio.Lock()
_CACHE: tuple[float, dict[str, S3OccupancyState]] | None = None
_S3_CLIENT: Any | None = None


def _read_body(response: dict[str, Any]) -> bytes:
    """Read an S3 response body completely and close it."""
    body = response["Body"]
    try:
        return body.read()
    finally:
        body.close()


def _sha256(data: bytes) -> str:
    """SHA-256 checksum of the bytes as hex."""
    return hashlib.sha256(data).hexdigest()


def _read_cycle(s3: Any) -> dict[str, S3OccupancyState]:
    """Read the latest archived GIS cycle: the manifest (its checksum is verified), then the
    archived readings of every lot. Raises an error when a check fails.
    """
    if not settings.S3_DATA_BUCKET:
        raise RuntimeError("S3_DATA_BUCKET is required for the GIS S3 reader")
    manifest_key = settings.GIS_S3_LATEST_MANIFEST_KEY
    response = s3.get_object(Bucket=settings.S3_DATA_BUCKET, Key=manifest_key)
    manifest_data = _read_body(response)
    if response.get("Metadata", {}).get("sha256") != _sha256(manifest_data):
        raise RuntimeError("latest GIS manifest checksum failed")
    manifest = json.loads(manifest_data)
    cycle_id = str(manifest.get("collection_cycle_id", ""))
    raw_key = str(manifest.get("raw_s3_key", ""))
    parquet_key = str(manifest.get("parquet_s3_key", ""))
    raw_version = str(manifest.get("raw_version_id", ""))
    parquet_version = str(manifest.get("parquet_version_id", ""))
    if (
        not cycle_id
        or not raw_version
        or not parquet_version
        or not raw_key.startswith("raw/gis/year=")
        or not parquet_key.startswith("analytics/gis/year=")
        or cycle_id not in raw_key
        or cycle_id not in parquet_key
    ):
        raise RuntimeError("latest GIS manifest references an invalid cycle object")
    expected_count = int(manifest.get("record_count", 0))
    if not 0 < expected_count <= MAX_CYCLE_RECORDS:
        raise RuntimeError("latest GIS manifest record count is outside configured bounds")
    fetched_at = datetime.fromisoformat(str(manifest["fetched_at"])).astimezone(UTC)

    parquet_response = s3.get_object(
        Bucket=settings.S3_DATA_BUCKET,
        Key=parquet_key,
        VersionId=parquet_version,
    )
    parquet_data = _read_body(parquet_response)
    if _sha256(parquet_data) != manifest.get("parquet_sha256"):
        raise RuntimeError("latest GIS Parquet checksum failed")
    checksum = parquet_response.get("ChecksumSHA256")
    if checksum:
        import base64

        actual_checksum = base64.b64encode(hashlib.sha256(parquet_data).digest()).decode("ascii")
        if actual_checksum != checksum:
            raise RuntimeError("latest GIS Parquet S3 checksum failed")
    if parquet_response.get("VersionId") != parquet_version:
        raise RuntimeError("latest GIS Parquet version does not match its manifest")

    table = pq.read_table(io.BytesIO(parquet_data))
    if table.num_rows != expected_count or "lot_source_id" not in table.column_names:
        raise RuntimeError("latest GIS Parquet record count or schema failed")
    cycle_ids = set(table.column("collection_cycle_id").to_pylist())
    if cycle_ids != {cycle_id}:
        raise RuntimeError("latest GIS Parquet contains a different collection cycle")
    source_ids = table.column("lot_source_id").to_pylist()
    if len(source_ids) != len(set(source_ids)):
        raise RuntimeError("latest GIS Parquet contains duplicate lot IDs")

    statuses = table.column("occupancy_status").to_pylist()
    observed_times = table.column("observed_at").to_pylist()
    readings = {}
    for source_id, status, observed_at in zip(source_ids, statuses, observed_times, strict=True):
        try:
            parsed_status = LotStatus(status)
        except (ValueError, TypeError):
            parsed_status = LotStatus.UNKNOWN
        lot_id = f"tlv_{source_id}"
        readings[lot_id] = S3OccupancyState(
            status=parsed_status,
            observed_at=observed_at.astimezone(UTC) if observed_at else None,
            fetched_at=fetched_at,
        )
    return readings


def _client() -> Any:
    """The shared S3 client, created on first use."""
    global _S3_CLIENT
    if _S3_CLIENT is None:
        _S3_CLIENT = create_s3_client(region=settings.AWS_REGION)
    return _S3_CLIENT


def _read_with_stale_fallback() -> dict[str, S3OccupancyState]:
    """Read the latest cycle; if that fails, use the previously read cycle from memory for a
    limited time instead of failing.
    """
    global _CACHE
    now = time.monotonic()
    try:
        readings = _read_cycle(_client())
    except Exception as exc:
        if _CACHE and now - _CACHE[0] <= CACHE_MAX_STALE_SECONDS:
            logger.warning(
                "latest GIS S3 read failed; using bounded in-memory cycle (%s)", type(exc).__name__
            )
            return _CACHE[1]
        raise
    _CACHE = (now, readings)
    return readings


async def get_latest_occupancies(
    lot_ids: list[str], now: datetime | None = None
) -> dict[str, S3OccupancyState]:
    """Read one checksum-verified cycle, caching it in memory only."""
    del now  # timestamps are preserved from the authoritative cycle manifest
    if not lot_ids:
        return {}
    global _CACHE
    monotonic_now = time.monotonic()
    async with _CACHE_LOCK:
        if _CACHE and monotonic_now - _CACHE[0] <= settings.GIS_S3_LATEST_CACHE_SECONDS:
            cycle = _CACHE[1]
        else:
            cycle = await asyncio.to_thread(_read_with_stale_fallback)
        return {lot_id: cycle[lot_id] for lot_id in lot_ids if lot_id in cycle}


def reset_reader_cache() -> None:
    """Clear process-local state for isolated tests and controlled configuration changes."""
    global _CACHE, _S3_CLIENT
    _CACHE = None
    _S3_CLIENT = None
