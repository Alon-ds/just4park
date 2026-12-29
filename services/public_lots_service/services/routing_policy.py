"""One server-side policy in front of every Amazon Location Routes call.

Search V2 and the direct driving-eta endpoint both go through ``routing_policy``.

Scope: all limits, counters and request coalescing live in this process. With several
worker processes or replicas each one enforces its own limits, so the effective totals
multiply. Enforcing them across processes needs a shared store, which is not implemented.

Results are never cached after a call completes; only concurrent identical requests share
one call. Storing provider results requires a review of the provider terms first.
"""

import asyncio
import logging
import time
import uuid
from collections import Counter, deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import cast

import boto3
from botocore import UNSIGNED
from botocore.config import Config

from services.public_lots_service.services.navigation_provider import (
    RoutesClient,
    driving_seconds,
    walking_seconds,
)
from services.shared.config import settings
from services.shared.errors import AppError

logger = logging.getLogger(__name__)

ROUTES_DISABLED = "ROUTES_DISABLED"
ROUTES_RATE_LIMITED = "ROUTES_RATE_LIMITED"
ROUTES_BUDGET_EXHAUSTED = "ROUTES_BUDGET_EXHAUSTED"
ROUTES_TIMEOUT = "ROUTES_TIMEOUT"
ROUTES_UNAVAILABLE = "ROUTES_UNAVAILABLE"

USER_WINDOW_SECONDS = 60.0
BUDGET_WINDOW_SECONDS = 86_400.0

Point = tuple[float, float]

# ---------------------------------------------------------------------------
# API key management
# ---------------------------------------------------------------------------

_api_key_cache: str | None = None
_api_key_cache_signature: tuple[str, int, int, int] | None = None


def _read_api_key() -> str | None:
    """Read the API key from the configured file, refreshing when the file changes.

    Returns ``None`` when no key file is configured or the file is unavailable.
    A missing configured key is handled as a routing error; IAM signing is selected
    only when no API-key file path is configured.

    The key is never logged, printed or included in error responses.
    """
    global _api_key_cache, _api_key_cache_signature  # noqa: PLW0603
    key_path = settings.AWS_LOCATION_API_KEY_FILE.strip()
    if not key_path:
        _api_key_cache = None
        _api_key_cache_signature = None
        return None
    try:
        path = Path(key_path)
        stat = path.stat()
        signature = (key_path, stat.st_ino, stat.st_mtime_ns, stat.st_size)
        if signature == _api_key_cache_signature and _api_key_cache is not None:
            return _api_key_cache
        raw = path.read_text().strip()
        if not raw:
            logger.warning("api_key_file_empty path=%s", key_path)
            _api_key_cache = None
            _api_key_cache_signature = signature
            return None
        _api_key_cache = raw
        _api_key_cache_signature = signature
        logger.info("api_key_loaded path=%s length=%d", key_path, len(raw))
        return _api_key_cache
    except OSError:
        logger.warning("api_key_file_unreadable path=%s", key_path)
        _api_key_cache = None
        _api_key_cache_signature = None
        return None


def invalidate_api_key_cache() -> None:
    """Force re-reading the key file on next call (supports key rotation)."""
    global _api_key_cache, _api_key_cache_signature  # noqa: PLW0603
    _api_key_cache = None
    _api_key_cache_signature = None


def make_routes_client() -> RoutesClient:
    """Create the AWS routes client: with an API key read from a file when one is configured,
    otherwise with signed AWS credentials.
    """
    if settings.AWS_LOCATION_API_KEY_FILE.strip():
        # API-key auth: unsigned requests with Key parameter injected per call.
        return _ApiKeyRoutesClient(
            boto3.client(
                "geo-routes",
                region_name=settings.AWS_REGION,
                config=Config(
                    signature_version=UNSIGNED,
                    connect_timeout=3,
                    read_timeout=5,
                    retries={"total_max_attempts": 1},
                ),
            ),
            _read_api_key,
        )
    # Fallback: IAM/STS credential signing (for cloud deployment or local STS sessions).
    return boto3.client(
        "geo-routes",
        region_name=settings.AWS_REGION,
        config=Config(connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 1}),
    )


class _ApiKeyRoutesClient:
    """Wraps a boto3 geo-routes client, injecting the ``Key`` parameter."""

    def __init__(self, inner: RoutesClient, api_key_provider: Callable[[], str | None]) -> None:
        """Wrap a routes client and a function that returns the API key."""
        self._inner = inner
        self._api_key_provider = api_key_provider

    def calculate_routes(self, **kwargs: object) -> dict:
        """Add the current API key to the call and forward it; raises a missing-credentials error
        when there is no key.
        """
        api_key = self._api_key_provider()
        if not api_key:
            from botocore.exceptions import NoCredentialsError

            raise NoCredentialsError()
        kwargs["Key"] = api_key
        return self._inner.calculate_routes(**kwargs)


@dataclass
class _Shared:
    """A route request that is running, with the number of callers waiting for it."""

    task: "asyncio.Task[object]"
    waiters: int = 0


class RoutingPolicy:
    """The single gate in front of every paid route call. It can turn routing off, limits each user
    per minute and the whole server per day, shares one call between identical simultaneous
    requests, runs calls on a bounded thread pool with a deadline, and keeps usage counters.
    """

    def __init__(
        self,
        client_factory: Callable[[], RoutesClient] = make_routes_client,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create the policy with a routes-client factory and a clock (both replaceable for tests)."""
        self._client_factory = client_factory
        self._clock = clock
        self.reset()

    def reset(self) -> None:
        """Drop all state. Threads already inside the provider finish on the old executor."""
        old: ThreadPoolExecutor | None = getattr(self, "_executor", None)
        if old is not None:
            old.shutdown(wait=False, cancel_futures=True)
        self._executor: ThreadPoolExecutor | None = None
        self._client: RoutesClient | None = None
        self._inflight: dict[tuple[object, ...], _Shared] = {}
        self._user_calls: dict[uuid.UUID, deque[float]] = {}
        self._budget: deque[float] = deque()
        self._metrics: Counter[str] = Counter()
        self._running_past_deadline: set[Future[object]] = set()

    async def drive(
        self, user_id: uuid.UUID, origin: Point, destination: Point, departure: datetime | None
    ) -> int:
        """Get the driving time in seconds, with traffic, through the policy (limits, sharing and
        budget apply).

        If `departure` is None, the route is calculated for "leave now".
        """
        exact_departure = departure.astimezone(UTC) if departure is not None else None
        return cast(
            int,
            await self._run(
                user_id,
                ("car", origin, destination, exact_departure),
                lambda client: driving_seconds(client, origin, destination, departure),
            ),
        )

    async def walk(
        self, user_id: uuid.UUID, origin: Point, destination: Point
    ) -> tuple[int, float | None, list[Point] | None]:
        """Get the walking time in seconds, the route distance in metres and the path points, through
        the policy.
        """
        return cast(
            tuple[int, float | None, list[Point] | None],
            await self._run(
                user_id,
                ("pedestrian", origin, destination),
                lambda client: walking_seconds(client, origin, destination),
            ),
        )

    def usage(self) -> dict[str, object]:
        """Counters for monitoring: the budget used and its limit, whether routing is enabled,
        calls past their deadline, and the counts of calls, successes, failures, timeouts,
        shared calls and refusals.
        """
        self._expire(self._budget, BUDGET_WINDOW_SECONDS)
        names = (
            "provider_calls",
            "succeeded",
            "failed",
            "timed_out",
            "deduplicated",
            "rejected_rate",
            "rejected_budget",
        )
        return {
            "scope": "per_process",
            "enabled": settings.SEARCH_V2_ROUTING_ENABLED,
            "budget_used": len(self._budget),
            "budget_limit": settings.SEARCH_V2_ROUTE_CALLS_PER_DAY,
            "running_past_deadline": len(self._running_past_deadline),
            **{name: self._metrics[name] for name in names},
        }

    def _expire(self, calls: deque[float], window: float) -> None:
        """Remove the call timestamps that are older than the window."""
        cutoff = self._clock() - window
        while calls and calls[0] <= cutoff:
            calls.popleft()

    def _admit(self, user_id: uuid.UUID) -> float:
        """Count one paid route call for this user and for the daily budget, or refuse it.

        It raises ROUTES_RATE_LIMITED (429) when the user has used up the calls allowed per minute,
        and ROUTES_BUDGET_EXHAUSTED (503) when the whole server has used the calls allowed per day.
        Old call records are removed first. Returns the time of the call.
        """
        for idle_user, calls in list(self._user_calls.items()):
            self._expire(calls, USER_WINDOW_SECONDS)
            if not calls:
                del self._user_calls[idle_user]
        user_calls = self._user_calls.setdefault(user_id, deque())
        if len(user_calls) >= settings.SEARCH_V2_ROUTE_CALLS_PER_USER_PER_MINUTE:
            self._metrics["rejected_rate"] += 1
            raise AppError(ROUTES_RATE_LIMITED, "Too many route requests; retry shortly", 429)
        self._expire(self._budget, BUDGET_WINDOW_SECONDS)
        if len(self._budget) >= settings.SEARCH_V2_ROUTE_CALLS_PER_DAY:
            self._metrics["rejected_budget"] += 1
            raise AppError(ROUTES_BUDGET_EXHAUSTED, "Route request budget is exhausted", 503)
        stamp = self._clock()
        user_calls.append(stamp)
        self._budget.append(stamp)
        return stamp

    async def _run(
        self,
        user_id: uuid.UUID,
        key: tuple[object, ...],
        call: Callable[[RoutesClient], object],
    ) -> object:
        """Run a route call through the policy: refuse it when routing is disabled, join an
        identical running call of the same user, or admit a new one (checking the limits).
        """
        if not settings.SEARCH_V2_ROUTING_ENABLED:
            raise AppError(ROUTES_DISABLED, "Route estimation is disabled by server policy", 503)
        # Coalescing is intentionally per user: cross-user coalescing would let a
        # caller bypass the authenticated per-user admission limit.
        inflight_key = (user_id, *key)
        shared = self._inflight.get(inflight_key)
        if shared is None or shared.task.done():
            stamp = self._admit(user_id)
            shared = _Shared(asyncio.create_task(self._execute(call, stamp)))
            self._inflight[inflight_key] = shared
            shared.task.add_done_callback(partial(self._forget, inflight_key))
        else:
            self._metrics["deduplicated"] += 1
        shared.waiters += 1
        try:
            return await asyncio.shield(shared.task)
        finally:
            shared.waiters -= 1
            # Nobody is waiting any more: do not start a call whose result is unwanted.
            if shared.waiters == 0 and not shared.task.done():
                shared.task.cancel()

    def _forget(self, key: tuple[object, ...], task: "asyncio.Task[object]") -> None:
        """Remove a finished call from the running calls, and mark its exception as read."""
        shared = self._inflight.get(key)
        if shared is not None and shared.task is task:
            del self._inflight[key]
        if not task.cancelled():
            task.exception()  # mark retrieved; waiters receive it through shield()

    async def _execute(self, call: Callable[[RoutesClient], object], stamp: float) -> object:
        """Run one provider call on a limited pool of worker threads, with a time limit.

        The limit covers waiting in the queue, creating the client and the call itself. The pool
        size is also the limit of parallel routing calls. A thread cannot be stopped, so a call that
        is too slow keeps its worker busy until it ends.
        """
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=settings.SEARCH_V2_ROUTE_CONCURRENCY, thread_name_prefix="routes"
            )
        timeout = settings.SEARCH_V2_ROUTE_TIMEOUT_SECONDS
        expires = time.monotonic() + timeout
        reached_provider = False

        def job() -> object:
            """The work done on the thread pool: create the client if needed, refuse to call the
            provider when the deadline has already passed, then make the call.
            """
            nonlocal reached_provider
            if self._client is None:
                self._client = self._client_factory()
            if time.monotonic() >= expires:
                raise TimeoutError("route deadline passed before the provider call")
            reached_provider = True
            return call(self._client)

        future = self._executor.submit(job)
        try:
            result = await asyncio.wait_for(asyncio.wrap_future(future), timeout)
        except TimeoutError as exc:
            self._metrics["timed_out"] += 1
            raise AppError(ROUTES_TIMEOUT, "Route estimate timed out", 504) from exc
        except AppError:
            self._metrics["failed"] += 1
            raise
        except Exception as exc:
            self._metrics["failed"] += 1
            raise AppError(ROUTES_UNAVAILABLE, "Route estimate is unavailable", 502) from exc
        else:
            self._metrics["succeeded"] += 1
            return result
        finally:
            never_started = future.cancel() or future.cancelled()
            if not future.done():
                self._running_past_deadline.add(future)
                future.add_done_callback(self._running_past_deadline.discard)
            # A job past its deadline refuses to call, so an unreached provider stays so.
            will_not_call = never_started or future.done() or time.monotonic() >= expires
            if reached_provider:
                self._metrics["provider_calls"] += 1
            elif will_not_call and stamp in self._budget:
                self._budget.remove(stamp)  # refunded: nothing was sent to the provider


routing_policy = RoutingPolicy()
