import asyncio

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
