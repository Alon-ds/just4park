"""EventBridge-scheduled Lambda: asks public-lots-service to pull the Tel Aviv GIS layer.

Configuration (Lambda environment variables):
  INGEST_URL        https://<domain>/api/lots/v1/lots/ingest
  INTERNAL_API_KEY  shared secret sent as the X-Internal-Key header

Any failure raises, so Lambda records the invocation as failed (and EventBridge retries it).
"""

import json
import logging
import os
from typing import Any

import httpx

logger = logging.getLogger()
logger.setLevel(logging.INFO)

TIMEOUT_S = 20.0

# Tests inject an httpx.MockTransport here; None means the real network.
TRANSPORT: httpx.BaseTransport | None = None


def _require_env(name: str) -> str:
    """The value of an environment variable; raises an error when it is missing or empty."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable {name}")
    return value


def handler(event: dict[str, Any] | None, context: Any) -> dict[str, Any]:
    """The Lambda entry point, run on a schedule. It sends the internal key to the lots service's
    ingest endpoint, which pulls the GIS layer, and raises an error (so the run is retried) when
    the request fails.
    """
    url = _require_env("INGEST_URL")
    key = _require_env("INTERNAL_API_KEY")
    try:
        with httpx.Client(timeout=TIMEOUT_S, transport=TRANSPORT) as client:
            response = client.post(url, headers={"X-Internal-Key": key})
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        logger.error("GIS ingest failed: HTTP %s %s", exc.response.status_code, exc.response.text)
        raise
    except httpx.HTTPError:
        logger.exception("GIS ingest request failed")
        raise
    result: dict[str, Any] = response.json()
    logger.info("GIS ingest ok: %s", json.dumps(result))
    return result
