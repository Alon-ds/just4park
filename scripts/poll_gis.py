"""Poll the protected public-lots ingest endpoint on a fixed interval."""

import asyncio
import logging
import os

import httpx

logger = logging.getLogger(__name__)


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable {name}")
    return value


async def poll_once(client: httpx.AsyncClient, url: str, key: str) -> dict[str, int]:
    response = await client.post(url, headers={"X-Internal-Key": key})
    response.raise_for_status()
    return response.json()


async def main() -> None:
    url = _required("GIS_INGEST_URL")
    key = _required("INTERNAL_API_KEY")
    interval = int(os.environ.get("GIS_POLL_INTERVAL_SECONDS", "600"))
    if interval != 600:
        raise RuntimeError("GIS_POLL_INTERVAL_SECONDS must be 600 (ten minutes)")
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            try:
                result = await poll_once(client, url, key)
                logger.info("GIS ingest completed: %s", result)
            except (httpx.HTTPError, ValueError, TypeError):
                logger.exception("GIS ingest failed")
            await asyncio.sleep(interval)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
