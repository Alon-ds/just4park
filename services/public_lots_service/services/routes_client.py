"""Shared boto3 geo-routes client with rolling daily budget enforcement."""

import threading
import time

import boto3
from botocore.config import Config

from services.public_lots_service.services.navigation_provider import RoutesClient
from services.shared.config import settings
from services.shared.errors import AppError

_BUDGET_WINDOW = 86_400.0

_lock = threading.Lock()
_client: RoutesClient | None = None
_call_times: list[float] = []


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


def check_budget() -> None:
    now = time.monotonic()
    cutoff = now - _BUDGET_WINDOW
    with _lock:
        while _call_times and _call_times[0] < cutoff:
            _call_times.pop(0)
        if len(_call_times) >= settings.SEARCH_V2_ROUTE_CALLS_PER_DAY:
            raise AppError(
                "ROUTES_BUDGET_EXHAUSTED",
                "Daily route API budget exhausted",
                429,
            )
        _call_times.append(now)


def budget_remaining() -> int:
    now = time.monotonic()
    cutoff = now - _BUDGET_WINDOW
    with _lock:
        while _call_times and _call_times[0] < cutoff:
            _call_times.pop(0)
        return max(0, settings.SEARCH_V2_ROUTE_CALLS_PER_DAY - len(_call_times))
