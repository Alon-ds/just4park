"""Development-only synthetic Friday to Sunday profiles.

The real historical aggregate has no observations for weekday 4-6.  This builds an
ESTIMATE from the real Monday-Thursday profiles plus fixed, documented assumptions.
It is never an observation: every profile is marked synthetic, it has its own schema
so the production reader rejects it, and it must not be merged into the real file.

Assumptions (unverified against data, adjust with real weekend observations):
- Sunday is a working day in Israel, so it copies the Monday-Thursday pattern.
- Friday after 12:00 local time and Saturday until 19:00 local time lean one step
  toward AVAILABLE (less commuter demand).
- Friday before 12:00 local time and Saturday after 19:00 follow the weekday pattern.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any, cast

SYNTHETIC_SCHEMA = "historical_availability_aggregate_synthetic_v1"
LOCAL_UTC_OFFSET_HOURS = 2  # Israel standard time; DST shifts this by one hour
FRIDAY, SATURDAY, SUNDAY = 4, 5, 6
_ORDER = ["FULL", "LIMITED", "AVAILABLE"]


def _lean_available(status: str) -> str:
    """The status one step more available (FULL to LIMITED to AVAILABLE)."""
    return _ORDER[min(_ORDER.index(status) + 1, len(_ORDER) - 1)]


def _leans_available(weekday: int, minute_bucket: int) -> bool:
    """True for the times when weekend lots are assumed to be emptier: Friday from 12:00 and
    Saturday until 19:00 (local time).
    """
    local_hour = ((minute_bucket // 60) + LOCAL_UTC_OFFSET_HOURS) % 24
    return (weekday == FRIDAY and local_hour >= 12) or (weekday == SATURDAY and local_hour < 19)


def _majority(counts: Counter[str]) -> str:
    """The most common status; on a tie, the more crowded one (safer for drivers)."""
    # Ties resolve toward the more crowded status (safer for drivers).
    return max(counts, key=lambda s: (counts[s], -_ORDER.index(s)))


def _profile(
    lot_id: str, weekday: int, minute: int, base: str, cutoff: str, basis: str
) -> dict[str, object]:
    """One synthetic profile row for a lot, weekday and time bucket, marked as synthetic and with
    no real observations.
    """
    status = _lean_available(base) if _leans_available(weekday, minute) else base
    return {
        "lot_id": lot_id,
        "weekday": weekday,
        "minute_bucket": minute,
        "status": status,
        "status_counts": {},
        "unique_observations": 0,
        "distinct_dates": 0,
        "latest_evidence_timestamp": cutoff,
        "synthetic": True,
        "basis": basis,
    }


def build_synthetic_weekend(
    real: dict[str, object], lot_ids: list[str] | None = None
) -> dict[str, object]:
    """Friday-Sunday estimates for lots with history; every weekday for lots without any.

    Lots without history (``lot_ids`` minus the lots in ``real``) get the region-wide
    majority pattern of the real Monday-Thursday profiles (``basis: regional_pattern``).
    """
    by_bucket: dict[tuple[str, int], Counter[str]] = defaultdict(Counter)
    regional: dict[int, Counter[str]] = defaultdict(Counter)
    real_profiles = cast("list[dict[str, Any]]", real["profiles"])
    for p in real_profiles:
        if p["weekday"] <= 3 and p["status"] in _ORDER:
            by_bucket[(p["lot_id"], p["minute_bucket"])][p["status"]] += 1
            regional[p["minute_bucket"]][p["status"]] += 1
    cutoff = str(real["cutoff"])
    profiles = []
    for (lot_id, minute), counts in sorted(by_bucket.items()):
        for weekday in (FRIDAY, SATURDAY, SUNDAY):
            profiles.append(
                _profile(lot_id, weekday, minute, _majority(counts), cutoff, "lot_pattern")
            )
    with_history = {lot for lot, _ in by_bucket}
    for lot_id in sorted(set(lot_ids or []) - with_history):
        for minute, counts in sorted(regional.items()):
            for weekday in range(7):
                profiles.append(
                    _profile(lot_id, weekday, minute, _majority(counts), cutoff, "regional_pattern")
                )
    return {
        "schema": SYNTHETIC_SCHEMA,
        "synthetic": True,
        "research_only": True,
        "generated_at": datetime.now(UTC).isoformat(),
        "derived_from_cutoff": cutoff,
        "source": "synthetic_estimate_from_monday_thursday_profiles",
        "profiles": profiles,
    }
