"""In-flight coalescing for identical per-user Search V2 requests."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from copy import deepcopy
from typing import TypeVar

T = TypeVar("T")


class SearchSingleFlight:
    """Join concurrent identical requests without caching completed responses.

    The owner executes inline so its database session remains valid. Cancelling
    the owner cancels the shared operation and wakes waiters; cancelling a
    waiter is shielded from the owner. The key must include user identity.
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._inflight: dict[str, asyncio.Future[object]] = {}

    async def run(self, key: str, operation: Callable[[], Awaitable[T]]) -> T:
        async with self._lock:
            future = self._inflight.get(key)
            owner = future is None
            if future is None:
                future = asyncio.get_running_loop().create_future()
                self._inflight[key] = future

        if not owner:
            result = await asyncio.shield(future)
            return _copy_result(result)  # type: ignore[return-value]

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
            return _copy_result(result)
        finally:
            async with self._lock:
                if self._inflight.get(key) is future:
                    del self._inflight[key]


def _copy_result(result: object) -> object:
    model_copy = getattr(result, "model_copy", None)
    if callable(model_copy):
        return model_copy(deep=True)
    return deepcopy(result)
