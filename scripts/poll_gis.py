"""Poll the protected public-lots ingest endpoint on a fixed interval."""

import asyncio
import logging
import os
import uuid
from datetime import UTC, datetime

import httpx

logger = logging.getLogger(__name__)
POLL_INTERVAL_SECONDS = 600


def _required(name: str) -> str:
    """The value of an environment variable; raises an error when it is missing or empty."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable {name}")
    return value


async def poll_once(
    client: httpx.AsyncClient,
    url: str,
    key: str,
    *,
    cycle_id: str | None = None,
    scheduled_at: datetime | None = None,
) -> dict[str, int]:
    """Call the lots service's ingest endpoint once, with the internal key and a cycle id and
    scheduled time (so a retry is recognized), and return its counts.
    """
    cycle_id = cycle_id or str(uuid.uuid4())
    scheduled_at = scheduled_at or datetime.now(UTC)
    response = await client.post(
        url,
        headers={
            "X-Internal-Key": key,
            "X-Collection-Cycle-Id": cycle_id,
            "X-Scheduled-At": scheduled_at.isoformat(),
        },
    )
    response.raise_for_status()
    return response.json()


async def poll_with_retry(
    client: httpx.AsyncClient,
    url: str,
    key: str,
    *,
    cycle_id: str,
    scheduled_at: datetime,
    attempts: int = 3,
) -> dict[str, int]:
    """Retry one scheduled collection with the same id and bounded backoff."""
    if attempts < 1:
        raise ValueError("attempts must be positive")
    for attempt in range(attempts):
        try:
            return await poll_once(client, url, key, cycle_id=cycle_id, scheduled_at=scheduled_at)
        except (httpx.HTTPError, ValueError, TypeError):
            if attempt + 1 == attempts:
                raise
            await asyncio.sleep((2**attempt) * 2)
    raise AssertionError("unreachable")


async def main() -> None:
    """Poll the ingest endpoint every 10 minutes, forever. The interval is checked to be exactly
    600 seconds.
    """
    url = _required("GIS_INGEST_URL")
    key = _required("INTERNAL_API_KEY")
    interval = int(os.environ.get("GIS_POLL_INTERVAL_SECONDS", str(POLL_INTERVAL_SECONDS)))
    if interval != POLL_INTERVAL_SECONDS:
        raise RuntimeError("GIS_POLL_INTERVAL_SECONDS must be 600")
    async with httpx.AsyncClient(timeout=30) as client:
        next_run = asyncio.get_running_loop().time()
        while True:
            scheduled_at = datetime.now(UTC)
            cycle_id = str(uuid.uuid4())
            try:
                result = await poll_with_retry(
                    client, url, key, cycle_id=cycle_id, scheduled_at=scheduled_at
                )
                logger.info("GIS ingest completed: %s", result)
            except (httpx.HTTPError, ValueError, TypeError):
                logger.exception("GIS ingest failed")
            next_run += interval
            loop_now = asyncio.get_running_loop().time()
            while next_run <= loop_now:
                next_run += interval
            delay = next_run - loop_now
            await asyncio.sleep(delay)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
