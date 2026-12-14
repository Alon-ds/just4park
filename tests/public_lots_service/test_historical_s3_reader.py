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
