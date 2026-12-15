from __future__ import annotations

import gzip
import hashlib
import io
import json
import uuid
from datetime import UTC, datetime

import pyarrow.parquet as pq
import pytest

from services.public_lots_service.routes import lots as lots_routes
from services.public_lots_service.services.gis_s3_archive import (
    _parquet_batch,
    _put_verify,
    _raw_batch,
)
from services.shared.config import settings
from services.shared.models.s3_archive import GISArchiveOutbox

PAYLOAD = {
    "collection_cycle_id": "fc4f38a7-4ca5-4539-aa1e-345dcf0d940a",
    "scheduled_at": "2026-12-09T12:00:00+00:00",
    "fetched_at": "2026-12-09T12:00:04+00:00",
    "source": "tel_aviv_gis_layer_970",
    "records": [
        {
            "lot_id": "lot-1",
            "name": "Municipal lot",
            "lat": 32.07,
            "lon": 34.77,
            "status": "AVAILABLE",
            "observed_at": 1796817600000,
            "source_imported_at": "2026-12-09T11:55:00Z",
            "capacity": 80,
        }
    ],
}


class _Body:
    def __init__(self, payload: bytes) -> None:
        self.stream = io.BytesIO(payload)
        self.closed = False

    def iter_chunks(self, chunk_size: int = 1024):
        while chunk := self.stream.read(chunk_size):
            yield chunk

    def close(self) -> None:
        self.closed = True


class _S3:
    def __init__(self) -> None:
        self.objects: dict[str, dict[str, object]] = {}
        self.put_count = 0

    def head_object(self, *, Bucket: str, Key: str):
        if Key not in self.objects:
            from botocore.exceptions import ClientError

            raise ClientError(
                {"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "HeadObject",
            )
        return self.objects[Key]["head"]

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, **kwargs):
        self.put_count += 1
        digest = hashlib.sha256(Body).hexdigest()
        self.objects[Key] = {
            "data": Body,
            "version": f"version-{self.put_count}",
            "head": {
                "Metadata": {
                    "sha256": digest,
                    "collection-cycle-id": kwargs["Metadata"]["collection-cycle-id"],
                },
                "VersionId": f"version-{self.put_count}",
            },
        }
        return {"VersionId": f"version-{self.put_count}"}

    def get_object(self, *, Bucket: str, Key: str, VersionId: str):
        item = self.objects[Key]
        assert VersionId == item["version"]
        return {"Body": _Body(item["data"])}


def test_gzip_batches_are_deterministic_and_preserve_clock_fields() -> None:
    first = _raw_batch(PAYLOAD)
    second = _raw_batch(PAYLOAD)
    decoded = json.loads(gzip.decompress(first))
    assert first == second
    assert decoded["fetched_at"] == "2026-12-09T12:00:04+00:00"
    assert decoded["records"][0]["observed_at"] == 1796817600000


def test_parquet_batch_is_partitionable_and_keeps_fetched_at_separate() -> None:
    table = pq.read_table(io.BytesIO(_parquet_batch(PAYLOAD)))
    row = table.to_pylist()[0]
    assert row["collection_cycle_id"] == PAYLOAD["collection_cycle_id"]
    assert row["fetched_at"] == datetime(2026, 12, 9, 12, 0, 4, tzinfo=UTC)
    assert row["provider_observed_at_ms"] == 1796817600000
    assert row["status"] == "AVAILABLE"


def test_s3_batch_key_is_idempotent_and_refuses_changed_content() -> None:
    client = _S3()
    data = _raw_batch(PAYLOAD)
    cycle_id = PAYLOAD["collection_cycle_id"]
    first = _put_verify(
        client,
        bucket="just4park-data-prod",
        key="raw/test/cycle.json.gz",
        data=data,
        cycle_id=cycle_id,
    )
    second = _put_verify(
        client,
        bucket="just4park-data-prod",
        key="raw/test/cycle.json.gz",
        data=data,
        cycle_id=cycle_id,
    )
    assert first == second == "version-1"
    assert client.put_count == 1
    with pytest.raises(RuntimeError, match="different content"):
        _put_verify(
            client,
            bucket="just4park-data-prod",
            key="raw/test/cycle.json.gz",
            data=data + b"changed",
            cycle_id=cycle_id,
        )


async def test_retry_of_committed_cycle_returns_outbox_result_without_refetch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cycle_id = uuid.uuid4()
    record = GISArchiveOutbox(
        collection_cycle_id=cycle_id,
        scheduled_at=datetime(2026, 12, 9, 12, 0, tzinfo=UTC),
        fetched_at=datetime(2026, 12, 9, 12, 0, 4, tzinfo=UTC),
        payload={"forecast_bin_count": 798},
        payload_sha256="0" * 64,
        record_count=94,
        snapshot_count=94,
    )

    class ExistingCycleSession:
        async def scalar(self, statement):
            return record

    async def fail_if_fetched():
        raise AssertionError("retry must reuse the committed outbox cycle")

    monkeypatch.setattr(settings, "S3_ARCHIVE_ENABLED", True)
    monkeypatch.setattr(lots_routes, "fetch_layer_970", fail_if_fetched)
    result = await lots_routes.ingest(
        session=ExistingCycleSession(),
        x_collection_cycle_id=cycle_id,
        x_scheduled_at=record.scheduled_at,
    )

    assert result == {"lots_upserted": 94, "snapshots_created": 94, "forecast_bins": 798}
