"""One server-side policy in front of every Amazon Location Routes call.

Search V2 and the direct driving-eta endpoint both go through ``routing_policy``.

Scope: all limits, counters and request coalescing live in this process. With several
worker processes or replicas each one enforces its own limits, so the effective totals
multiply. Enforcing them across processes needs a shared store, which is not implemented.

Results are never cached after a call completes; only concurrent identical requests share
one call. Storing provider results requires a review of the provider terms first.
"""

import asyncio
import time
import uuid
from collections import Counter, deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial

import boto3
from botocore.config import Config

from services.public_lots_service.services.mock_routing_provider import MockRoutingProvider
from services.public_lots_service.services.navigation_provider import (
    RoutesClient,
    driving_seconds,
    walking_seconds,
)
from services.shared.config import settings
from services.shared.errors import AppError

ROUTES_DISABLED = "ROUTES_DISABLED"
ROUTES_RATE_LIMITED = "ROUTES_RATE_LIMITED"
ROUTES_BUDGET_EXHAUSTED = "ROUTES_BUDGET_EXHAUSTED"
ROUTES_TIMEOUT = "ROUTES_TIMEOUT"
ROUTES_UNAVAILABLE = "ROUTES_UNAVAILABLE"

USER_WINDOW_SECONDS = 60.0
BUDGET_WINDOW_SECONDS = 86_400.0

Point = tuple[float, float]


def make_routes_client() -> RoutesClient:
    return boto3.client(
        "geo-routes",
        region_name=settings.AWS_REGION,
        # total_max_attempts counts the first try: no retries, so one admission is one call.
        config=Config(connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 1}),
    )


@dataclass
class _Shared:
    task: "asyncio.Task[int]"
    waiters: int = 0


class RoutingPolicy:
    def __init__(
        self,
        client_factory: Callable[[], RoutesClient] = make_routes_client,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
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
        self._running_past_deadline: set[Future[int]] = set()

    async def drive(
        self, user_id: uuid.UUID, origin: Point, destination: Point, departure: datetime
    ) -> int:
        """Driving duration in seconds with traffic for ``departure``."""
        if settings.ROUTING_PROVIDER == "mock":
            if settings.ENV != "dev":
                raise AppError(ROUTES_DISABLED, "Mock routing is restricted to development", 503)
            if not settings.SEARCH_V2_ROUTING_ENABLED:
                raise AppError(
                    ROUTES_DISABLED, "Route estimation is disabled by server policy", 503
                )
            return MockRoutingProvider.driving_seconds(origin, destination)
        if settings.ROUTING_PROVIDER != "amazon_location_routes_v2":
            raise AppError(ROUTES_DISABLED, "Unknown routing provider", 503)
        exact_departure = departure.astimezone(UTC)
        return await self._run(
            user_id,
            ("car", origin, destination, exact_departure),
            lambda client: driving_seconds(client, origin, destination, departure),
        )

    async def walk(self, user_id: uuid.UUID, origin: Point, destination: Point) -> int:
        """Pedestrian duration in seconds."""
        if settings.ROUTING_PROVIDER == "mock":
            if settings.ENV != "dev":
                raise AppError(ROUTES_DISABLED, "Mock routing is restricted to development", 503)
            if not settings.SEARCH_V2_ROUTING_ENABLED:
                raise AppError(
                    ROUTES_DISABLED, "Route estimation is disabled by server policy", 503
                )
            return MockRoutingProvider.walking_seconds(origin, destination)
        if settings.ROUTING_PROVIDER != "amazon_location_routes_v2":
            raise AppError(ROUTES_DISABLED, "Unknown routing provider", 503)
        return await self._run(
            user_id,
            ("pedestrian", origin, destination),
            lambda client: walking_seconds(client, origin, destination),
        )

    def usage(self) -> dict[str, object]:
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

    def can_initialize_client(self) -> bool:
        """Check local configuration and SDK availability without credential probing."""
        if not settings.SEARCH_V2_ROUTING_ENABLED:
            return False
        if settings.ROUTING_PROVIDER == "mock":
            return settings.ENV == "dev"
        try:
            import boto3  # noqa: F401
        except ImportError:
            return False
        return bool(
            settings.AWS_REGION and settings.ROUTING_PROVIDER == "amazon_location_routes_v2"
        )

    def _expire(self, calls: deque[float], window: float) -> None:
        cutoff = self._clock() - window
        while calls and calls[0] <= cutoff:
            calls.popleft()

    def _admit(self, user_id: uuid.UUID) -> float:
        """Charge one provider call to the user and the shared budget, or refuse it."""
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
        call: Callable[[RoutesClient], int],
    ) -> int:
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

    def _forget(self, key: tuple[object, ...], task: "asyncio.Task[int]") -> None:
        shared = self._inflight.get(key)
        if shared is not None and shared.task is task:
            del self._inflight[key]
        if not task.cancelled():
            task.exception()  # mark retrieved; waiters receive it through shield()

    async def _execute(self, call: Callable[[RoutesClient], int], stamp: float) -> int:
        """Run one call on the bounded pool under a deadline covering queue, init and call.

        The pool size is the cross-request concurrency limit. A thread cannot be
        interrupted, so one that outlives its deadline keeps occupying its worker.
        """
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=settings.SEARCH_V2_ROUTE_CONCURRENCY, thread_name_prefix="routes"
            )
        timeout = settings.SEARCH_V2_ROUTE_TIMEOUT_SECONDS
        expires = time.monotonic() + timeout
        reached_provider = False

        def job() -> int:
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
