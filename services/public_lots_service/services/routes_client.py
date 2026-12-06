"""Shared boto3 geo-routes client with rolling daily budget enforcement."""

import asyncio
import hashlib
import logging
import threading
import time
from datetime import datetime

import boto3
from botocore.config import Config

from services.public_lots_service.services.navigation_provider import RoutesClient
from services.shared.config import settings
from services.shared.errors import AppError

logger = logging.getLogger(__name__)

_BUDGET_WINDOW = 86_400.0
_CACHE_TTL = 300.0
_MAX_CONCURRENT = 5

_lock = threading.Lock()
_client: RoutesClient | None = None
_call_times: list[float] = []
_cache: dict[str, tuple[float, object]] = {}
_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(_MAX_CONCURRENT)
    return _semaphore


def get_routes_client() -> RoutesClient:
    global _client
    if _client is None:
        with _lock:
            if _client is None:
                _client = boto3.client(
                    "geo-routes",
                    region_name=settings.AWS_REGION,
                    config=Config(
                        connect_timeout=3,
                        read_timeout=5,
                        retries={"total_max_attempts": 1},
                    ),
                )
    return _client


def _prune_expired() -> None:
    now = time.monotonic()
    cutoff = now - _BUDGET_WINDOW
    while _call_times and _call_times[0] < cutoff:
        _call_times.pop(0)


def reserve_budget(count: int = 1) -> None:
    with _lock:
        _prune_expired()
        if len(_call_times) + count > settings.SEARCH_V2_ROUTE_CALLS_PER_DAY:
            raise AppError(
                "ROUTES_BUDGET_EXHAUSTED",
                "Daily route API budget exhausted",
                429,
            )
        now = time.monotonic()
        for _ in range(count):
            _call_times.append(now)


def release_budget(count: int = 1) -> None:
    with _lock:
        for _ in range(min(count, len(_call_times))):
            _call_times.pop()


def check_budget() -> None:
    reserve_budget(1)


def budget_remaining() -> int:
    with _lock:
        _prune_expired()
        return max(0, settings.SEARCH_V2_ROUTE_CALLS_PER_DAY - len(_call_times))


def _cache_key(
    origin: tuple[float, float],
    destination: tuple[float, float],
    departure: datetime,
    mode: str,
) -> str:
    dep_bucket = departure.strftime("%Y%m%d%H%M") if departure else "none"
    raw = f"{origin[0]:.5f},{origin[1]:.5f}|{destination[0]:.5f},{destination[1]:.5f}|{dep_bucket}|{mode}"
    return hashlib.md5(raw.encode()).hexdigest()


def cache_get(key: str) -> object | None:
    with _lock:
        entry = _cache.get(key)
        if entry is None:
            return None
        ts, value = entry
        if time.monotonic() - ts > _CACHE_TTL:
            del _cache[key]
            return None
        return value


def cache_put(key: str, value: object) -> None:
    with _lock:
        _cache[key] = (time.monotonic(), value)
        if len(_cache) > 1000:
            oldest_key = min(_cache, key=lambda k: _cache[k][0])
            del _cache[oldest_key]


async def with_concurrency_limit(coro: object) -> object:
    sem = _get_semaphore()
    async with sem:
        return await coro


def reset_for_testing() -> None:
    global _client, _semaphore
    with _lock:
        _call_times.clear()
        _cache.clear()
        _client = None
        _semaphore = None
