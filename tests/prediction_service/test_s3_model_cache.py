from __future__ import annotations

import hashlib
import io

import pytest

from services.prediction_service.s3_model_cache import ensure_model_cached


class _Body:
    def __init__(self, payload: bytes) -> None:
        self.stream = io.BytesIO(payload)
        self.closed = False

    def read(self, size: int = -1) -> bytes:
        return self.stream.read(size)

    def close(self) -> None:
        self.closed = True


class _S3:
    def __init__(self, payload: bytes | None = None, error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error
        self.calls: list[dict[str, str]] = []
        self.body: _Body | None = None

    def get_object(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        self.body = _Body(self.payload or b"")
        return {"Body": self.body}


def test_s3_model_download_is_checksum_verified_and_atomically_cached(tmp_path) -> None:
    artifact = b'{"format":"just4park-json-model-v1"}'
    digest = hashlib.sha256(artifact).hexdigest()
    s3 = _S3(artifact)

    result = ensure_model_cached(
        bucket="just4park-data-prod",
        key="models/parking-availability-v1/1.0.0/parking-v1.json",
        expected_sha256=digest,
        cache_dir=tmp_path,
        region="us-east-1",
        version_id="version-1",
        s3_client=s3,
    )

    assert result.read_bytes() == artifact
    assert s3.calls == [
        {
            "Bucket": "just4park-data-prod",
            "Key": "models/parking-availability-v1/1.0.0/parking-v1.json",
            "VersionId": "version-1",
        }
    ]
    assert s3.body is not None and s3.body.closed
    assert result.stat().st_mode & 0o777 == 0o600
    assert not list(tmp_path.glob(".model-*.tmp"))


def test_trusted_cache_survives_s3_unavailability_without_request(tmp_path) -> None:
    artifact = b"trusted cached v1 artifact"
    digest = hashlib.sha256(artifact).hexdigest()
    destination = tmp_path / f"parking-v1-{digest}.json"
    destination.write_bytes(artifact)
    s3 = _S3(error=RuntimeError("offline"))

    result = ensure_model_cached(
        bucket="just4park-data-prod",
        key="models/parking-availability-v1/1.0.0/parking-v1.json",
        expected_sha256=digest,
        cache_dir=tmp_path,
        region="us-east-1",
        s3_client=s3,
    )

    assert result == destination
    assert s3.calls == []


def test_s3_failure_without_trusted_cache_fails_closed(tmp_path) -> None:
    digest = "a" * 64
    s3 = _S3(error=RuntimeError("offline"))
    with pytest.raises(RuntimeError, match="offline"):
        ensure_model_cached(
            bucket="just4park-data-prod",
            key="models/parking-availability-v1/1.0.0/parking-v1.json",
            expected_sha256=digest,
            cache_dir=tmp_path,
            region="us-east-1",
            s3_client=s3,
        )


def test_bad_s3_checksum_does_not_replace_cache(tmp_path) -> None:
    trusted = b"trusted"
    expected = hashlib.sha256(trusted).hexdigest()
    destination = tmp_path / f"parking-v1-{expected}.json"
    destination.write_bytes(trusted)
    corrupted = _S3(b"corrupted")

    result = ensure_model_cached(
        bucket="just4park-data-prod",
        key="models/parking-availability-v1/1.0.0/parking-v1.json",
        expected_sha256=expected,
        cache_dir=tmp_path,
        region="us-east-1",
        s3_client=corrupted,
    )

    assert result.read_bytes() == trusted
