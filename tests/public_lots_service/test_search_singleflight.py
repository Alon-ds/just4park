import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from services.public_lots_service.services.search_singleflight import SearchSingleFlight


@pytest.mark.asyncio
async def test_identical_concurrent_searches_run_once_and_return_independent_results() -> None:
    flight = SearchSingleFlight()
    calls = 0
    started = asyncio.Event()

    async def operation() -> dict[str, list[int]]:
        nonlocal calls
        calls += 1
        started.set()
        await asyncio.sleep(0.02)
        return {"items": [1]}

    first = asyncio.create_task(flight.run("user-a:request", operation))
    await started.wait()
    second = asyncio.create_task(flight.run("user-a:request", operation))
    a, b = await asyncio.gather(first, second)
    assert calls == 1
    a["items"].append(2)
    assert b == {"items": [1]}


@pytest.mark.asyncio
async def test_cancelled_waiter_does_not_cancel_owner_search() -> None:
    flight = SearchSingleFlight()
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return "done"

    owner = asyncio.create_task(flight.run("user-a:request", operation))
    await started.wait()
    waiter = asyncio.create_task(flight.run("user-a:request", operation))
    await asyncio.sleep(0)
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter
    release.set()
    assert await owner == "done"
    assert calls == 1


@pytest.mark.asyncio
async def test_owner_cancellation_cancels_shared_operation_and_cleans_flight() -> None:
    flight = SearchSingleFlight()
    started = asyncio.Event()
    calls = 0

    async def operation() -> None:
        nonlocal calls
        calls += 1
        started.set()
        await asyncio.Event().wait()

    owner = asyncio.create_task(flight.run("user-a:request", operation))
    await started.wait()
    waiter = asyncio.create_task(flight.run("user-a:request", operation))
    await asyncio.sleep(0)
    owner.cancel()
    with pytest.raises(asyncio.CancelledError):
        await owner
    with pytest.raises(asyncio.CancelledError):
        await waiter
    assert await flight.run("user-a:request", lambda: asyncio.sleep(0, result="retry")) == "retry"
    assert calls == 1


@pytest.mark.asyncio
async def test_replay_coalesces_sequential_submissions_until_expiry() -> None:
    from services.public_lots_service.services.search_singleflight import SearchReplay

    now = [100.0]
    replay = SearchReplay(ttl_seconds=10, max_entries=2, clock=lambda: now[0])
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        return f"result-{calls}"

    assert await replay.run("user:req-1", operation) == "result-1"
    assert await replay.run("user:req-1", operation) == "result-1"
    assert calls == 1
    now[0] = 111.0
    assert await replay.run("user:req-1", operation) == "result-2"
    assert calls == 2


@pytest.mark.asyncio
async def test_replay_refresh_bypasses_completed_result_but_keeps_singleflight() -> None:
    from services.public_lots_service.services.search_singleflight import SearchReplay

    replay = SearchReplay(ttl_seconds=10, max_entries=2, clock=lambda: 100.0)
    calls = 0

    async def operation() -> int:
        nonlocal calls
        calls += 1
        return calls

    assert await replay.run("k", operation) == 1
    assert await replay.run("k", operation, refresh=True) == 2
    assert await replay.run("k", operation) == 2
    assert calls == 2


@pytest.mark.asyncio
async def test_replay_result_ttl_can_expire_before_the_default_bound() -> None:
    from services.public_lots_service.services.search_singleflight import SearchReplay

    now = [100.0]
    replay = SearchReplay(ttl_seconds=8, max_entries=2, clock=lambda: now[0])
    calls = 0

    async def operation() -> dict[str, float]:
        nonlocal calls
        calls += 1
        return {"freshness_deadline_seconds": 2.0}

    def ttl(result: dict[str, float]) -> float:
        return result["freshness_deadline_seconds"]

    assert await replay.run("same-logical-search", operation, ttl_for_result=ttl) == {
        "freshness_deadline_seconds": 2.0
    }
    now[0] = 101.9
    await replay.run("same-logical-search", operation, ttl_for_result=ttl)
    assert calls == 1
    now[0] = 102.1
    await replay.run("same-logical-search", operation, ttl_for_result=ttl)
    assert calls == 2


def test_search_replay_ttl_stops_before_live_occupancy_becomes_stale() -> None:
    from services.public_lots_service.routes.lots import _search_response_replay_ttl_seconds
    from services.shared.schemas.search_v2 import AvailabilitySource

    generated_at = datetime(2030, 1, 1, tzinfo=UTC)
    live = SimpleNamespace(
        current_occupancy=SimpleNamespace(
            source=AvailabilitySource.live,
            observed_at=generated_at - timedelta(minutes=9, seconds=59),
        )
    )
    response = SimpleNamespace(
        recommendations=[live], unknown_price_alternatives=[], generated_at=generated_at
    )
    assert _search_response_replay_ttl_seconds(response) == pytest.approx(0.75)

    live.current_occupancy.observed_at = None
    assert _search_response_replay_ttl_seconds(response) == 0
