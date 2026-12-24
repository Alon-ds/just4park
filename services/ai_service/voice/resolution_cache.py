"""Short-lived in-memory cache for resolved destinations.

Amazon Location Core results may be kept only briefly in memory, never on disk
or in a database. Entries live for ``ttl_s`` seconds and the cache holds at most
``max_items`` entries. Only the normalized spoken text is stored as the key; no
request metadata or user identifiers. Nothing is logged. One worker per
process, so there is no locking.
"""

import time
from collections import OrderedDict
from collections.abc import Callable

from services.ai_service.voice.landmarks import normalize_text
from services.ai_service.voice.resolve import Resolution

_CACHEABLE = frozenset({"resolved", "ambiguous"})


def cache_key(text: str) -> str:
    return normalize_text(text)


class ResolutionCache:
    def __init__(
        self,
        ttl_s: int,
        max_items: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl_s = ttl_s
        self._max_items = max_items
        self._clock = clock
        self._items: OrderedDict[str, tuple[float, Resolution]] = OrderedDict()

    def get(self, key: str) -> Resolution | None:
        entry = self._items.get(key)
        if entry is None:
            return None
        stored_at, value = entry
        if self._clock() - stored_at > self._ttl_s:
            del self._items[key]
            return None
        return value

    def put(self, key: str, value: Resolution) -> None:
        if value.status not in _CACHEABLE or value.is_provisional:
            return
        self._items.pop(key, None)
        self._items[key] = (self._clock(), value)
        while len(self._items) > self._max_items:
            self._items.popitem(last=False)
