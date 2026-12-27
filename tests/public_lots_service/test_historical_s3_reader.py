import json
from datetime import UTC, datetime

import pytest

from services.public_lots_service.services import historical_s3_reader as reader


class _Body:
    def __init__(self, data):
        self.data = data

    def read(self, n=-1):
        return self.data[:n]

    def close(self):
        pass


class _S3:
    def __init__(self, objects):
        self.objects = objects
        self.calls = 0

    def get_object(self, **kwargs):
        self.calls += 1
        return {"Body": _Body(self.objects[kwargs["Key"]])}


@pytest.mark.asyncio
async def test_checksum_verified_and_cache_reused(monkeypatch):
    artifact = {"schema": "historical_availability_aggregate_v1", "profiles": []}
    raw = json.dumps(artifact).encode()
    import hashlib

    manifest = json.dumps(
        {"artifact_key": "aggregate.json", "sha256": hashlib.sha256(raw).hexdigest()}
    ).encode()
    s3 = _S3({"manifest.json": manifest, "aggregate.json": raw})
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_ENABLED", True)
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_MANIFEST_KEY", "manifest.json")
    monkeypatch.setattr(reader.settings, "S3_DATA_BUCKET", "bucket")
    monkeypatch.setattr(reader, "_CLIENT", s3)
    reader.reset_cache()
    monkeypatch.setattr(reader, "_CLIENT", s3)
    assert await reader.get_historical_evidence("tlv_17", datetime.now(UTC)) is None
    assert await reader.get_historical_evidence("tlv_17", datetime.now(UTC)) is None
    assert s3.calls == 2


@pytest.mark.asyncio
async def test_checksum_mismatch_fails_closed(monkeypatch):
    s3 = _S3(
        {
            "manifest.json": b'{"artifact_key":"aggregate.json","sha256":"bad"}',
            "aggregate.json": b"{}",
        }
    )
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_ENABLED", True)
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_MANIFEST_KEY", "manifest.json")
    monkeypatch.setattr(reader.settings, "S3_DATA_BUCKET", "bucket")
    reader.reset_cache()
    monkeypatch.setattr(reader, "_CLIENT", s3)
    assert await reader.get_historical_evidence("tlv_17", datetime.now(UTC)) is None


class _StrictS3(_S3):
    """Mimics boto3 parameter validation: VersionId must be a string when passed."""

    def get_object(self, **kwargs):
        if "VersionId" in kwargs and not isinstance(kwargs["VersionId"], str):
            raise TypeError("Invalid type for parameter VersionId")
        return super().get_object(**kwargs)


@pytest.mark.asyncio
async def test_manifest_without_version_id_does_not_send_version_id(monkeypatch):
    import hashlib

    raw = json.dumps({"schema": "historical_availability_aggregate_v1", "profiles": []}).encode()
    manifest = json.dumps(
        {"artifact_key": "aggregate.json", "sha256": hashlib.sha256(raw).hexdigest()}
    ).encode()
    s3 = _StrictS3({"manifest.json": manifest, "aggregate.json": raw})
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_ENABLED", True)
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_MANIFEST_KEY", "manifest.json")
    monkeypatch.setattr(reader.settings, "S3_DATA_BUCKET", "bucket")
    reader.reset_cache()
    monkeypatch.setattr(reader, "_CLIENT", s3)
    await reader.get_historical_evidence("tlv_17", datetime.now(UTC))
    assert s3.calls == 2


def _ready(monkeypatch, s3):
    import hashlib

    raw = json.dumps({"schema": "historical_availability_aggregate_v1", "profiles": []}).encode()
    s3.objects["manifest.json"] = json.dumps(
        {"artifact_key": "aggregate.json", "sha256": hashlib.sha256(raw).hexdigest()}
    ).encode()
    s3.objects["aggregate.json"] = raw
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_ENABLED", True)
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_MANIFEST_KEY", "manifest.json")
    monkeypatch.setattr(reader.settings, "S3_DATA_BUCKET", "bucket")
    monkeypatch.setattr(reader.settings, "HISTORICAL_S3_AGGREGATE_CACHE_SECONDS", 0)
    reader.reset_cache()


@pytest.mark.asyncio
async def test_failed_refresh_keeps_serving_the_last_loaded_aggregate(monkeypatch):
    s3 = _S3({})
    _ready(monkeypatch, s3)
    monkeypatch.setattr(reader, "_CLIENT", s3)
    assert await reader._get_artifact() is not None
    s3.objects.clear()  # the next refresh fails
    assert await reader._get_artifact() is not None


@pytest.mark.asyncio
async def test_s3_client_is_created_once_and_reused(monkeypatch):
    s3 = _S3({})
    _ready(monkeypatch, s3)
    created = []
    monkeypatch.setattr(reader, "create_s3_client", lambda **kwargs: created.append(1) or s3)
    await reader._get_artifact()
    await reader._get_artifact()
    assert len(created) == 1
