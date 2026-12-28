"""Small process-local Search V2 counters and bounded latency samples."""

from __future__ import annotations

from collections import Counter, deque
from threading import Lock


class SearchMetrics:
    """Thread-safe counters and a window of recent latencies for the search."""

    def __init__(self, sample_limit: int = 4096) -> None:
        """Create empty counters and a latency window of up to `sample_limit` samples."""
        self._lock = Lock()
        self._counts: Counter[str] = Counter()
        self._latencies: deque[float] = deque(maxlen=sample_limit)

    def increment(self, name: str, amount: int = 1) -> None:
        """Add `amount` to the named counter."""
        with self._lock:
            self._counts[name] += amount

    def observe_latency(self, seconds: float) -> None:
        """Record the duration of one search execution."""
        with self._lock:
            self._latencies.append(seconds)

    def snapshot(self) -> dict[str, int | float | None]:
        """The counters, plus the 95th-percentile latency and the number of samples."""
        with self._lock:
            ordered = sorted(self._latencies)
            p95 = (
                ordered[min(len(ordered) - 1, int((len(ordered) - 1) * 0.95))] if ordered else None
            )
            result: dict[str, int | float | None] = dict(self._counts)
            result["execution_latency_p95_seconds"] = p95
            result["latency_samples"] = len(ordered)
            return result


search_metrics = SearchMetrics()
