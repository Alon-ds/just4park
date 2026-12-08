"""Shared provider controls for every Amazon Location call. The provider is always mocked."""

import asyncio
import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import httpx
import pytest

from services.public_lots_service.services.routing_policy import RoutingPolicy
from services.shared.config import settings
from services.shared.errors import AppError

ORIGIN = (31.9, 34.8)
DEPARTURE = datetime(2030, 1, 1, 8, 0, tzinfo=UTC)
USER = uuid.UUID(int=1)
OTHER = uuid.UUID(int=2)


class FakeProvider:
    def __init__(self) -> None:
        self.calls = 0
        self.active = 0
        self.max_active = 0
        self.release = threading.Event()
        self.release.set()
        self.error: Exception | None = None
        self.departures: list[str] = []
        self._lock = threading.Lock()

    def calculate_routes(self, **kwargs: object) -> dict:
        with self._lock:
            self.calls += 1
            self.active += 1
            self.departures.append(str(kwargs.get("DepartureTime", "")))
            self.max_active = max(self.max_active, self.active)
        try:
            self.release.wait(timeout=5)
            if self.error is not None:
                raise self.error
            return {"Routes": [{"Summary": {"Duration": 600}}]}
        finally:
            with self._lock:
                self.active -= 1


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def configure(monkeypatch: pytest.MonkeyPatch):
    def apply(**values: object) -> None:
        for name, value in values.items():
            monkeypatch.setattr(settings, f"SEARCH_V2_{name}", value)

    apply(
        ROUTING_ENABLED=True,
        ROUTE_CONCURRENCY=2,
        ROUTE_TIMEOUT_SECONDS=2.0,
        ROUTE_CALLS_PER_USER_PER_MINUTE=100,
        ROUTE_CALLS_PER_DAY=1000,
    )
    return apply


@pytest.fixture
def provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def policy(configure, provider: FakeProvider, clock: Clock) -> Iterator[RoutingPolicy]:
    instance = RoutingPolicy(client_factory=lambda: provider, clock=clock)
    yield instance
    provider.release.set()
    instance.reset()


def drive(policy: RoutingPolicy, n: int = 0, user: uuid.UUID = USER):
    return policy.drive(user, ORIGIN, (32.0 + n / 1000, 34.8), DEPARTURE)


async def until(condition) -> None:
    for _ in range(200):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not reached")


async def expect_error(awaitable, code: str) -> AppError:
    with pytest.raises(AppError) as caught:
        await awaitable
    assert caught.value.code == code
    return caught.value


async def test_disabled_policy_never_builds_a_client(configure, clock: Clock) -> None:
    configure(ROUTING_ENABLED=False)

    def forbidden() -> FakeProvider:
        raise AssertionError("client must not be built")

    await expect_error(
        drive(RoutingPolicy(client_factory=forbidden, clock=clock)), "ROUTES_DISABLED"
    )


async def test_concurrency_is_bounded_across_independent_callers(
    policy: RoutingPolicy, provider: FakeProvider
) -> None:
    provider.release.clear()
    tasks = [asyncio.create_task(drive(policy, n, user)) for n in range(3) for user in (USER,)]
    tasks += [asyncio.create_task(drive(policy, n, OTHER)) for n in range(3, 6)]
    await until(lambda: provider.active == 2)
    provider.release.set()
    assert await asyncio.gather(*tasks) == [600] * 6
    assert provider.max_active == 2


async def test_identical_concurrent_requests_share_one_provider_call(
    policy: RoutingPolicy, provider: FakeProvider
) -> None:
    provider.release.clear()
    tasks = [asyncio.create_task(drive(policy, user=u)) for u in (USER, USER)]
    tasks.append(asyncio.create_task(drive(policy, user=OTHER)))
    await until(lambda: provider.active == 2)
    provider.release.set()
    assert await asyncio.gather(*tasks) == [600] * 3
    assert provider.calls == 2
    assert policy.usage()["deduplicated"] == 1


async def test_departure_seconds_are_part_of_coalescing_key(
    policy: RoutingPolicy, provider: FakeProvider
) -> None:
    first = DEPARTURE.replace(second=1)
    second = DEPARTURE.replace(second=59)
    await asyncio.gather(
        policy.drive(USER, ORIGIN, (32.0, 34.8), first),
        policy.drive(USER, ORIGIN, (32.0, 34.8), second),
    )
    assert provider.calls == 2
    assert sorted(provider.departures) == [
        "2030-01-01T08:00:01Z",
        "2030-01-01T08:00:59Z",
    ]


async def test_completed_results_are_not_cached(
    policy: RoutingPolicy, provider: FakeProvider
) -> None:
    await drive(policy)
    await drive(policy)
    assert provider.calls == 2


async def test_per_user_rate_limit_slides_and_does_not_affect_others(
    configure, policy: RoutingPolicy, provider: FakeProvider, clock: Clock
) -> None:
    configure(ROUTE_CALLS_PER_USER_PER_MINUTE=2)
    await drive(policy, 1)
    await drive(policy, 2)
    error = await expect_error(drive(policy, 3), "ROUTES_RATE_LIMITED")
    assert error.status == 429
    await drive(policy, 3, OTHER)
    clock.now += 61
    await drive(policy, 4)
    assert provider.calls == 4


async def test_exhausted_shared_budget_blocks_the_provider(
    configure, policy: RoutingPolicy, provider: FakeProvider, clock: Clock
) -> None:
    configure(ROUTE_CALLS_PER_DAY=2)
    await drive(policy, 1)
    await drive(policy, 2, OTHER)
    await expect_error(drive(policy, 3), "ROUTES_BUDGET_EXHAUSTED")
    assert provider.calls == 2
    clock.now += 86_401
    await drive(policy, 3)


async def test_deadline_includes_queue_wait_and_refunds_unstarted_calls(
    configure, policy: RoutingPolicy, provider: FakeProvider
) -> None:
    configure(ROUTE_CONCURRENCY=1, ROUTE_TIMEOUT_SECONDS=0.2)
    provider.release.clear()
    results = await asyncio.gather(drive(policy, 1), drive(policy, 2), return_exceptions=True)
    assert [getattr(r, "code", r) for r in results] == ["ROUTES_TIMEOUT"] * 2
    assert provider.calls == 1
    assert policy.usage()["budget_used"] == 1


async def test_thread_that_outlives_its_deadline_keeps_its_slot(
    configure, policy: RoutingPolicy, provider: FakeProvider
) -> None:
    configure(ROUTE_CONCURRENCY=1, ROUTE_TIMEOUT_SECONDS=0.2)
    provider.release.clear()
    await expect_error(drive(policy, 1), "ROUTES_TIMEOUT")
    assert policy.usage()["running_past_deadline"] == 1
    await expect_error(drive(policy, 2), "ROUTES_TIMEOUT")
    assert provider.max_active == 1
    provider.release.set()
    await until(lambda: policy.usage()["running_past_deadline"] == 0)
    assert await drive(policy, 3) == 600


async def test_cancelled_caller_does_not_leave_a_queued_call(
    configure, policy: RoutingPolicy, provider: FakeProvider
) -> None:
    configure(ROUTE_CONCURRENCY=1)
    provider.release.clear()
    first = asyncio.create_task(drive(policy, 1))
    await until(lambda: provider.active == 1)
    queued = asyncio.create_task(drive(policy, 2))
    await asyncio.sleep(0.05)
    queued.cancel()
    with pytest.raises(asyncio.CancelledError):
        await queued
    provider.release.set()
    assert await first == 600
    await asyncio.sleep(0.05)
    assert provider.calls == 1
    assert policy.usage()["budget_used"] == 1


async def test_cancelling_one_waiter_keeps_the_shared_call_for_the_other(
    policy: RoutingPolicy, provider: FakeProvider
) -> None:
    provider.release.clear()
    leader = asyncio.create_task(drive(policy))
    follower = asyncio.create_task(drive(policy))
    await until(lambda: provider.active == 1)
    leader.cancel()
    await asyncio.sleep(0.05)
    provider.release.set()
    assert await follower == 600


async def test_provider_error_is_reported_and_the_next_call_works(
    policy: RoutingPolicy, provider: FakeProvider
) -> None:
    provider.error = RuntimeError("boom")
    await expect_error(drive(policy), "ROUTES_UNAVAILABLE")
    provider.error = None
    assert await drive(policy) == 600
    assert (policy.usage()["failed"], policy.usage()["succeeded"]) == (1, 1)


async def test_client_initialisation_is_inside_the_deadline_and_retried(
    configure, provider: FakeProvider, clock: Clock
) -> None:
    configure(ROUTE_TIMEOUT_SECONDS=0.2)
    attempts: list[int] = []

    def factory() -> FakeProvider:
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("no credentials")
        if len(attempts) == 2:
            threading.Event().wait(0.5)
        return provider

    policy = RoutingPolicy(client_factory=factory, clock=clock)
    try:
        await expect_error(drive(policy, 1), "ROUTES_UNAVAILABLE")
        await expect_error(drive(policy, 2), "ROUTES_TIMEOUT")
        await asyncio.sleep(0.5)
        assert await drive(policy, 3) == 600
    finally:
        policy.reset()


async def test_usage_endpoint_requires_the_internal_key(
    anon_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "k")
    assert (await anon_client.get("/v1/navigation/usage")).status_code == 401
    resp = await anon_client.get("/v1/navigation/usage", headers={"X-Internal-Key": "k"})
    assert resp.status_code == 200
    assert resp.json()["scope"] == "per_process"
