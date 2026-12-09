from __future__ import annotations

import hashlib
import io

import pytest

from scripts.backup_postgres_to_s3 import _upload_and_verify, run_backup


class _Body:
    def __init__(self, data: bytes) -> None:
        self._stream = io.BytesIO(data)
        self.closed = False

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)

    def close(self) -> None:
        self.closed = True


class _S3:
    def __init__(self, expected: bytes) -> None:
        self.expected = expected
        self.uploaded_parts: list[bytes] = []
        self.aborted = False
        self.completed = False

    def create_multipart_upload(self, **kwargs):
        assert kwargs["ExpectedBucketOwner"] == "123456789012"
        assert kwargs["ServerSideEncryption"] == "AES256"
        return {"UploadId": "upload-1"}

    def upload_part(self, **kwargs):
        data = kwargs["Body"]
        self.uploaded_parts.append(data)
        import base64

        checksum = base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")
        return {"ETag": f'"part-{kwargs["PartNumber"]}"', "ChecksumSHA256": checksum}

    def complete_multipart_upload(self, **kwargs):
        self.completed = True
        return {"VersionId": "version-1"}

    def abort_multipart_upload(self, **kwargs):
        self.aborted = True

    def get_object(self, **kwargs):
        assert kwargs["VersionId"] == "version-1"
        return {"Body": _Body(self.expected)}


def test_stream_upload_verifies_checksum_and_versioned_readback() -> None:
    payload = b"database dump stream"
    client = _S3(payload)
    result = _upload_and_verify(
        client,
        bucket="just4park-backups-prod",
        key="postgresql/test.dump",
        expected_owner="123456789012",
        dump_stream=io.BytesIO(payload),
        metadata={"alembic_revision": "b7c9d1e4f602"},
    )

    expected_hash = hashlib.sha256(payload).hexdigest()
    assert b"".join(client.uploaded_parts) == payload
    assert client.completed
    assert not client.aborted
    assert result["version_id"] == "version-1"
    assert result["bytes"] == len(payload)
    assert result["sha256"] == expected_hash
    assert result["readback_sha256"] == expected_hash


def test_stream_upload_aborts_multipart_when_pg_dump_fails() -> None:
    class FailedDump:
        def __call__(self) -> None:
            raise RuntimeError("pg_dump failed")

    payload = b"partial dump"
    client = _S3(payload)
    with pytest.raises(RuntimeError, match="pg_dump failed"):
        _upload_and_verify(
            client,
            bucket="just4park-backups-prod",
            key="postgresql/test-failed.dump",
            expected_owner="123456789012",
            dump_stream=io.BytesIO(payload),
            metadata={"alembic_revision": "b7c9d1e4f602"},
            before_complete=FailedDump(),
        )
    assert client.aborted
    assert not client.completed


def test_full_transfer_requires_explicit_confirmation_before_aws_access() -> None:
    with pytest.raises(RuntimeError, match="requires --confirm-transfer"):
        run_backup(
            "just4park-postgres-1",
            profile_name="just4park-backup",
            confirm_transfer=False,
        )
