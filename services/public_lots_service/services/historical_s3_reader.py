"""Read-only bounded loader for the compact historical availability aggregate."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
from typing import Any

from services.public_lots_service.services.historical_aggregate import (
    HistoricalEvidence,
    lookup_profile,
)
from services.public_lots_service.services.synthetic_weekend import SYNTHETIC_SCHEMA
from services.shared.aws_s3_session import create_s3_client
from services.shared.config import settings

logger = logging.getLogger(__name__)
MAX_ARTIFACT_BYTES = 5 * 1024 * 1024
# Downloading the multi-megabyte aggregate takes several seconds on a slow link.
LOAD_TIMEOUT_SECONDS = 30.0
# A failed refresh keeps serving the last loaded aggregate for at most this long.
MAX_STALE_SECONDS = 3600.0
_LOCK = asyncio.Lock()
_CACHE: tuple[float, dict[str, object]] | None = None
_CLIENT: Any | None = None


def _body(response: dict[str, Any]) -> bytes:
    """Read an S3 response body (at most the allowed size plus one byte, to detect a file that is
    too large) and close it.
    """
    body = response["Body"]
    try:
        return body.read(MAX_ARTIFACT_BYTES + 1)
    finally:
        body.close()


def _client() -> Any:
    """The shared S3 client, created on first use."""
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = create_s3_client(region=settings.AWS_REGION)
    return _CLIENT


def _load() -> dict[str, object]:
    """Read the manifest from S3, then the artifact it points to, and check the artifact's checksum
    against the manifest before returning it.
    """
    if not settings.S3_DATA_BUCKET:
        raise RuntimeError("S3_DATA_BUCKET is required for historical aggregate reader")
    client = _client()
    manifest_response = client.get_object(
        Bucket=settings.S3_DATA_BUCKET, Key=settings.HISTORICAL_S3_AGGREGATE_MANIFEST_KEY
    )
    manifest_data = _body(manifest_response)
    manifest = json.loads(manifest_data)
    key = str(manifest.get("artifact_key", ""))
    expected = str(manifest.get("sha256", ""))
    if not key or not expected:
        raise RuntimeError("historical aggregate manifest is incomplete")
    # boto3 rejects VersionId=None, so the argument is only sent when the manifest pins a version.
    version_args = {"VersionId": str(manifest["version_id"])} if manifest.get("version_id") else {}
    response = client.get_object(Bucket=settings.S3_DATA_BUCKET, Key=key, **version_args)
    data = _body(response)
    if len(data) > MAX_ARTIFACT_BYTES or hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError("historical aggregate checksum failed")
    artifact = json.loads(data)
    if artifact.get("schema") != "historical_availability_aggregate_v1":
        raise RuntimeError("unsupported historical aggregate schema")
    return artifact


async def _get_artifact() -> dict[str, object] | None:
    """The historical artifact, from a short-lived cache or loaded from S3 with a timeout. Returns
    None when the feature is off.
    """
    global _CACHE
    if not settings.HISTORICAL_S3_AGGREGATE_ENABLED:
        return None
    now = time.monotonic()
    async with _LOCK:
        if _CACHE and now - _CACHE[0] <= settings.HISTORICAL_S3_AGGREGATE_CACHE_SECONDS:
            return _CACHE[1]
        try:
            artifact = await asyncio.wait_for(
                asyncio.to_thread(_load), timeout=LOAD_TIMEOUT_SECONDS
            )
        except Exception as exc:
            if _CACHE and now - _CACHE[0] <= MAX_STALE_SECONDS:
                logger.warning(
                    "historical aggregate refresh failed; serving the last loaded one (%s)",
                    type(exc).__name__,
                )
                return _CACHE[1]
            logger.warning("historical aggregate unavailable (%s)", type(exc).__name__)
            return None
        _CACHE = (now, artifact)
        return artifact


async def warm_up() -> None:
    """Load the aggregate before the first search needs it."""
    await _get_artifact()


_SYNTHETIC_CACHE: tuple[str, float, dict[str, object] | None] | None = None


def _load_synthetic() -> dict[str, object] | None:
    """Development-only invented Friday-Sunday estimates; never merged with real data."""
    global _SYNTHETIC_CACHE
    path = settings.SYNTHETIC_WEEKEND_AGGREGATE_PATH.strip()
    if not path or settings.ENV != "dev":
        return None
    try:
        mtime = os.stat(path).st_mtime
        if _SYNTHETIC_CACHE and _SYNTHETIC_CACHE[:2] == (path, mtime):
            return _SYNTHETIC_CACHE[2]
        with open(path, "rb") as handle:
            data = handle.read(MAX_ARTIFACT_BYTES * 8 + 1)
        artifact = json.loads(data)
    except (OSError, ValueError) as exc:
        logger.warning("synthetic weekend aggregate unreadable (%s)", type(exc).__name__)
        return None
    if artifact.get("schema") != SYNTHETIC_SCHEMA or artifact.get("synthetic") is not True:
        logger.warning("synthetic weekend aggregate has an unexpected schema")
        artifact = None
    _SYNTHETIC_CACHE = (path, mtime, artifact)
    return artifact


async def get_synthetic_evidence(lot_id: str, target_at) -> HistoricalEvidence | None:
    """Development-only estimate, for horizons where real history is deliberately not used."""
    synthetic = await asyncio.to_thread(_load_synthetic)
    # Invented estimates are labelled as such and extend to the nearest hour on purpose.
    return (
        lookup_profile(
            synthetic, lot_id=lot_id, target_at=target_at, max_bucket_distance_minutes=None
        )
        if synthetic
        else None
    )


async def get_historical_evidence(lot_id: str, target_at) -> HistoricalEvidence | None:
    """Historical evidence for a lot at a target time: the real aggregate when it has a match,
    otherwise the labelled synthetic estimate (dev only), otherwise None.
    """
    artifact = await _get_artifact()
    real = lookup_profile(artifact, lot_id=lot_id, target_at=target_at) if artifact else None
    if real is not None:
        return real
    synthetic = await asyncio.to_thread(_load_synthetic)
    # Invented estimates are labelled as such and extend to the nearest hour on purpose.
    return (
        lookup_profile(
            synthetic, lot_id=lot_id, target_at=target_at, max_bucket_distance_minutes=None
        )
        if synthetic
        else None
    )


def diagnostics() -> dict[str, object]:
    """Whether the reader is enabled and cached, and the maximum artifact size."""
    return {
        "enabled": settings.HISTORICAL_S3_AGGREGATE_ENABLED,
        "cached": _CACHE is not None,
        "max_artifact_bytes": MAX_ARTIFACT_BYTES,
    }


def reset_cache() -> None:
    """Clear the cached artifacts and the S3 client (used by tests)."""
    global _CACHE, _CLIENT, _SYNTHETIC_CACHE
    _CACHE = None
    _CLIENT = None
    _SYNTHETIC_CACHE = None
