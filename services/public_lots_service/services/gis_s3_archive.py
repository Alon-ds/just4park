"""Durable retry worker for compressed GIS and analytical S3 batch exports."""

from __future__ import annotations

import asyncio
import base64
import gzip
import hashlib
import io
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from botocore.exceptions import ClientError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from services.shared.aws_s3_session import create_s3_client
from services.shared.config import settings
from services.shared.models.s3_archive import GISArchiveOutbox, GISArchiveWatermark

logger = logging.getLogger(__name__)
RETRY_BASE_SECONDS = 15
RETRY_MAX_SECONDS = 3600
WORKER_INTERVAL_SECONDS = 15


def _sha256(data: bytes) -> str:
    """SHA-256 checksum of the bytes as hex."""
    return hashlib.sha256(data).hexdigest()


def _canonical_json(payload: dict[str, Any]) -> bytes:
    """Serialize a payload to JSON bytes in a fixed form (sorted keys, no extra spaces, UTF-8), so
    the same data always gives the same bytes.
    """
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def _raw_batch(payload: dict[str, Any]) -> bytes:
    """The batch as gzip-compressed canonical JSON. The compression header is fixed, so the same
    batch always gives the same bytes.
    """
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as compressed:
        compressed.write(_canonical_json(payload))
    return output.getvalue()


def _parquet_batch(payload: dict[str, Any]) -> bytes:
    """The batch as Parquet bytes, with one row per lot record and the cycle id and times on every
    row.
    """
    rows = []
    scheduled_at = datetime.fromisoformat(str(payload["scheduled_at"]))
    fetched_at = datetime.fromisoformat(str(payload["fetched_at"]))
    cycle_id = str(payload["collection_cycle_id"])
    for record in payload["records"]:
        rows.append(
            {
                "collection_cycle_id": cycle_id,
                "scheduled_at": scheduled_at,
                "fetched_at": fetched_at,
                "lot_source_id": record["lot_id"],
                "name": record["name"],
                "latitude": record["lat"],
                "longitude": record["lon"],
                "status": record["status"],
                "provider_observed_at_ms": record.get("observed_at"),
                "source_imported_at": record.get("source_imported_at"),
                "capacity": record.get("capacity"),
            }
        )
    table = pa.Table.from_pylist(rows)
    output = io.BytesIO()
    pq.write_table(table, output, compression="zstd", version="2.6")
    return output.getvalue()


def _head_optional(s3, bucket: str, key: str) -> dict[str, Any] | None:
    """Metadata of an S3 object, or None when it does not exist (404); other errors are raised."""
    try:
        return s3.head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"404", "NoSuchKey", "NotFound"} or status == 404:
            return None
        raise


def _put_verify(s3, *, bucket: str, key: str, data: bytes, cycle_id: str) -> str:
    """Upload an object to S3 and read it back to check its checksum, returning its version id. If
    the key already exists with the same content it is accepted, and with different content the
    upload is refused (archives are never overwritten).
    """
    digest = _sha256(data)
    prior = _head_optional(s3, bucket, key)
    if prior is not None:
        metadata = prior.get("Metadata", {})
        if metadata.get("sha256") != digest or metadata.get("collection-cycle-id") != cycle_id:
            raise RuntimeError("existing S3 archive key has different content; refusing overwrite")
        version_id = prior.get("VersionId")
        if not version_id:
            raise RuntimeError("existing S3 archive object has no version ID")
        response = s3.get_object(Bucket=bucket, Key=key, VersionId=version_id)
        actual = hashlib.sha256()
        try:
            for chunk in response["Body"].iter_chunks(chunk_size=1024 * 1024):
                actual.update(chunk)
        finally:
            response["Body"].close()
        if actual.hexdigest() != digest:
            raise RuntimeError("existing S3 archive version checksum did not match")
        return version_id

    result = s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=data,
        ContentType="application/octet-stream",
        ServerSideEncryption="AES256",
        ChecksumAlgorithm="SHA256",
        ChecksumSHA256=base64.b64encode(hashlib.sha256(data).digest()).decode("ascii"),
        Metadata={"sha256": digest, "collection-cycle-id": cycle_id},
    )
    version_id = result.get("VersionId")
    if not version_id:
        raise RuntimeError("S3 archive bucket must return a version ID")
    response = s3.get_object(Bucket=bucket, Key=key, VersionId=version_id)
    actual = hashlib.sha256()
    try:
        body = response["Body"]
        for chunk in body.iter_chunks(chunk_size=1024 * 1024):
            actual.update(chunk)
    finally:
        response["Body"].close()
    if actual.hexdigest() != digest:
        raise RuntimeError("S3 archive readback checksum did not match uploaded bytes")
    return version_id


class GISArchiveStore:
    """Writes GIS archive batches to the S3 data bucket."""

    def __init__(self, s3_client=None) -> None:
        """Open the store for the configured bucket (an error if none is configured), with an S3
        client.
        """
        if not settings.S3_DATA_BUCKET:
            raise RuntimeError("S3_DATA_BUCKET is required when GIS archiving is enabled")
        self.bucket = settings.S3_DATA_BUCKET
        self.s3 = s3_client or create_s3_client(region=settings.AWS_REGION)

    def archive(self, outbox: GISArchiveOutbox) -> dict[str, str]:
        """Archive one batch under a date-and-cycle path: the raw gzip JSON and the Parquet file,
        each verified after upload. Returns their keys and version ids.
        """
        cycle_id = str(outbox.collection_cycle_id)
        moment = outbox.fetched_at.astimezone(UTC)
        prefix = (
            f"year={moment:%Y}/month={moment:%m}/day={moment:%d}/collection_cycle_id={cycle_id}"
        )
        raw_key = f"raw/gis/{prefix}.json.gz"
        parquet_key = f"analytics/gis/{prefix}.parquet"
        raw = _raw_batch(outbox.payload)
        parquet = _parquet_batch(outbox.payload)
        raw_version = _put_verify(
            self.s3, bucket=self.bucket, key=raw_key, data=raw, cycle_id=cycle_id
        )
        parquet_version = _put_verify(
            self.s3, bucket=self.bucket, key=parquet_key, data=parquet, cycle_id=cycle_id
        )
        return {
            "raw_key": raw_key,
            "raw_version_id": raw_version,
            "parquet_key": parquet_key,
            "parquet_version_id": parquet_version,
        }


async def archive_pending_once(
    session_factory: async_sessionmaker[AsyncSession], store: GISArchiveStore
) -> bool:
    """Archive one waiting batch from the outbox table, and return True if there was something to try.

    It locks the oldest batch that is ready (skipping rows other workers hold), uploads it to S3,
    and marks it archived with the S3 keys and version ids. If the upload fails, the failure is
    counted and the next try is delayed (15 seconds, doubling up to 1 hour). Returns False when no
    batch is waiting.
    """
    async with session_factory() as session:
        async with session.begin():
            row = await session.scalar(
                select(GISArchiveOutbox)
                .where(
                    GISArchiveOutbox.status == "pending",
                    GISArchiveOutbox.next_attempt_at <= datetime.now(UTC),
                )
                .order_by(GISArchiveOutbox.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if row is None:
                return False
            try:
                result = await asyncio.to_thread(store.archive, row)
            except Exception as exc:
                row.attempts += 1
                delay = min(
                    RETRY_BASE_SECONDS * (2 ** min(row.attempts - 1, 8)),
                    RETRY_MAX_SECONDS,
                )
                row.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay)
                row.last_error = type(exc).__name__[:500]
                logger.warning(
                    "GIS S3 archive failed for cycle %s; retry scheduled in %s seconds (%s)",
                    row.collection_cycle_id,
                    delay,
                    type(exc).__name__,
                )
                return True

            archived_at = datetime.now(UTC)
            row.status = "archived"
            row.raw_s3_key = result["raw_key"]
            row.raw_s3_version_id = result["raw_version_id"]
            row.parquet_s3_key = result["parquet_key"]
            row.parquet_s3_version_id = result["parquet_version_id"]
            row.archived_at = archived_at
            row.last_error = None
            await _advance_watermark(session, row, archived_at)
        return True


async def _advance_watermark(
    session: AsyncSession, row: GISArchiveOutbox, archived_at: datetime
) -> None:
    """Record that the batch was archived: update the single watermark row (last cycle and time,
    and the counts of batches, records and snapshots), creating it the first time.
    """
    watermark = await session.scalar(
        select(GISArchiveWatermark).where(GISArchiveWatermark.id == 1).with_for_update()
    )
    if watermark is None:
        watermark = GISArchiveWatermark(
            id=1,
            last_collection_cycle_id=row.collection_cycle_id,
            last_fetched_at=row.fetched_at,
            archived_batch_count=1,
            archived_record_count=row.record_count,
            archived_snapshot_count=row.snapshot_count,
            updated_at=archived_at,
        )
        session.add(watermark)
        return
    watermark.archived_batch_count += 1
    watermark.archived_record_count += row.record_count
    watermark.archived_snapshot_count += row.snapshot_count
    if watermark.last_fetched_at is None or row.fetched_at >= watermark.last_fetched_at:
        watermark.last_fetched_at = row.fetched_at
        watermark.last_collection_cycle_id = row.collection_cycle_id
    watermark.updated_at = archived_at


async def archive_worker(
    session_factory: async_sessionmaker[AsyncSession], *, stop_event: asyncio.Event
) -> None:
    """Keep archiving waiting batches until `stop_event` is set.

    It works through the outbox one batch at a time and then sleeps 15 seconds. After an error it
    also sleeps and creates a new store on the next round. It never downloads GIS data itself; it
    only uploads batches that ingestion has already saved.
    """
    store: GISArchiveStore | None = None
    while not stop_event.is_set():
        try:
            if store is None:
                store = GISArchiveStore()
            worked = await archive_pending_once(session_factory, store)
            if worked:
                continue
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("GIS S3 archive worker unavailable (%s)", type(exc).__name__)
            store = None
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=WORKER_INTERVAL_SECONDS)
        except TimeoutError:
            pass


def archive_format_status() -> dict[str, int | str]:
    """The archive timing settings: the 10-minute collection interval and the worker's retry
    interval.
    """
    return {"collection_interval_seconds": 600, "retry_interval_seconds": WORKER_INTERVAL_SECONDS}
