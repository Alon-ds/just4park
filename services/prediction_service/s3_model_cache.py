"""Versioned S3 model retrieval into a checksum-pinned local cache."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from services.shared.aws_s3_session import create_s3_client

_MODEL_CACHE_STATUS: dict[str, str] = {}


def model_cache_status() -> dict[str, str]:
    """Return a copy of the current model-cache status (where the model came from and its checksum),
    for diagnostics.
    """
    return dict(_MODEL_CACHE_STATUS)


def _sha256(path: Path) -> str:
    """Return the SHA-256 checksum of a file, read in 1 MB pieces."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_trusted_cache(path: Path, expected_sha256: str) -> bool:
    """Return True if the cached file exists and its checksum equals the expected one.

    Any read error counts as "not trusted".
    """
    try:
        return _sha256(path) == expected_sha256
    except OSError:
        return False


def ensure_model_cached(
    *,
    bucket: str,
    key: str,
    expected_sha256: str,
    cache_dir: str | Path,
    region: str,
    version_id: str | None = None,
    s3_client=None,
) -> Path:
    """Make sure the model file is on local disk, and return its path.

    If a local copy with the right checksum already exists, use it. Otherwise download it from S3
    into a temporary file, check the checksum, and only then move it into place. A file with the
    wrong checksum is never used. Meant to run once when the service starts.
    """
    if not bucket or not key or len(expected_sha256) != 64:
        raise ValueError("S3 model bucket, key, and SHA-256 are required")
    root = Path(cache_dir)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    destination = root / f"parking-v1-{expected_sha256}.json"
    if _is_trusted_cache(destination, expected_sha256):
        _MODEL_CACHE_STATUS.update({"source": "local-cache", "sha256": expected_sha256})
        return destination

    client = s3_client or create_s3_client(region=region)
    request = {"Bucket": bucket, "Key": key}
    if version_id:
        request["VersionId"] = version_id
    try:
        response = client.get_object(**request)
        downloaded_version = str(response.get("VersionId") or version_id or "")
        temporary_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=root, prefix=".model-", suffix=".tmp", delete=False
            ) as temporary:
                temporary_name = temporary.name
                digest = hashlib.sha256()
                body = response["Body"]
                while chunk := body.read(1024 * 1024):
                    temporary.write(chunk)
                    digest.update(chunk)
                temporary.flush()
                os.fsync(temporary.fileno())
            if digest.hexdigest() != expected_sha256:
                raise ValueError("downloaded model checksum does not match the trusted digest")
            os.chmod(temporary_name, 0o600)
            os.replace(temporary_name, destination)
            temporary_name = None
            directory_fd = os.open(root, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            response["Body"].close()
            if temporary_name is not None:
                Path(temporary_name).unlink(missing_ok=True)
        _MODEL_CACHE_STATUS.update(
            {"source": "s3", "sha256": expected_sha256, "version_id": downloaded_version}
        )
        return destination
    except Exception:
        if _is_trusted_cache(destination, expected_sha256):
            _MODEL_CACHE_STATUS.update(
                {"source": "local-cache-fallback", "sha256": expected_sha256}
            )
            return destination
        raise
