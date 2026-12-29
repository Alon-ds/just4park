"""In-flight coalescing for identical per-user Search V2 requests."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from copy import deepcopy
from typing import TypeVar, cast

T = TypeVar("T")


class SearchSingleFlight:
    """Make identical requests that run at the same time share one execution.

    If the same search is already running, a new identical request waits for its result instead of
    starting again. Finished results are not kept. The first caller runs the work itself, so its
    database session stays valid. If it is cancelled, everyone waiting is woken up. The key must
    include the user, so users never share results.
    """

    def __init__(self) -> None:
        """Create an empty table of running operations."""
        self._lock = asyncio.Lock()
        self._inflight: dict[str, asyncio.Future[object]] = {}

    async def run(self, key: str, operation: Callable[[], Awaitable[T]]) -> T:
        """Run `operation` once per key: if the same key is already running, wait for its result
        and return a copy of it instead of running again. A failure is passed to everyone who
        waited.
        """
        async with self._lock:
            future = self._inflight.get(key)
            owner = future is None
            if future is None:
                future = asyncio.get_running_loop().create_future()
                self._inflight[key] = future

        if not owner:
            result = await asyncio.shield(future)
            return cast(T, _copy_result(result))

        try:
            result = await operation()
        except asyncio.CancelledError:
            if not future.done():
                future.cancel()
            raise
        except Exception as exc:
            if not future.done():
                future.set_exception(exc)
                # Mark retrieved even if no waiter joined; awaiters still see it.
                future.exception()
            raise
        else:
            if not future.done():
                future.set_result(result)
            return cast(T, _copy_result(result))
        finally:
            async with self._lock:
                if self._inflight.get(key) is future:
                    del self._inflight[key]


def _copy_result(result: object) -> object:
    """A deep copy of a result, so that callers cannot change each other's data."""
    model_copy = getattr(result, "model_copy", None)
    if callable(model_copy):
        return model_copy(deep=True)
    return deepcopy(result)


class SearchReplay:
    """Remember a finished search result for a few seconds, so a client that repeats the same request
    gets the same answer.

    A result is kept only briefly (a time limit) and only a limited number are stored. It is used
    only when the client sends a stable request id. `refresh=True` skips the stored result but still
    joins a search that is already running.
    """

    def __init__(
        self,
        *,
        ttl_seconds: float = 8.0,
        max_entries: int = 512,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create a short-lived result cache with a time-to-live (default 8 seconds) and a maximum
        size.
        """
        if ttl_seconds <= 0 or max_entries < 1:
            raise ValueError("replay TTL and max_entries must be positive")
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._clock = clock
        self._lock = asyncio.Lock()
        self._completed: OrderedDict[str, tuple[float, object]] = OrderedDict()
        self._inflight = SearchSingleFlight()

    async def run(
        self,
        key: str,
        operation: Callable[[], Awaitable[T]],
        *,
        refresh: bool = False,
        ttl_for_result: Callable[[T], float] | None = None,
    ) -> T:
        """Return a recent result for the key if there is one (unless `refresh`), otherwise run the
        operation once (shared with identical running calls) and keep its result for the time-
        to-live.
        """
        async with self._lock:
            now = self._clock()
            self._expire(now)
            cached = self._completed.get(key)
            if cached is not None and not refresh:
                self._completed.move_to_end(key)
                return _copy_result(cached[1])  # type: ignore[return-value]
            if refresh:
                self._completed.pop(key, None)

        async def execute() -> T:
            """Run the operation, then keep its result for the time-to-live (never longer than the
            maximum, and dropping the oldest entries when the cache is full).
            """
            result = await operation()
            ttl = (
                self._ttl
                if ttl_for_result is None
                else min(self._ttl, max(0.0, ttl_for_result(result)))
            )
            async with self._lock:
                self._expire(self._clock())
                if ttl > 0:
                    self._completed[key] = (self._clock() + ttl, _copy_result(result))
                    self._completed.move_to_end(key)
                    while len(self._completed) > self._max_entries:
                        self._completed.popitem(last=False)
            return result

        return await self._inflight.run(key, execute)

    def _expire(self, now: float) -> None:
        """Remove the results whose time has run out."""
        expired = [key for key, (deadline, _) in self._completed.items() if deadline <= now]
        for key in expired:
            self._completed.pop(key, None)
