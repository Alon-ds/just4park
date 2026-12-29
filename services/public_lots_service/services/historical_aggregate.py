"""Compact, descriptive historical availability aggregate.

The aggregate is deliberately not a model artifact and cannot supply a
probability.  Inputs are already approved observations read from S3.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

VALID = {"AVAILABLE", "LIMITED", "FULL", "UNKNOWN", "CLOSED"}


@dataclass(frozen=True)
class HistoricalEvidence:
    """A status taken from the historical aggregate, with its source, the number of observations
    and distinct dates behind it, and flags that it is research-only and whether it is
    synthetic.
    """

    status: str
    source: str
    observed_at: datetime
    unique_observations: int
    distinct_dates: int
    research_only: bool = True
    synthetic: bool = False


def _parse_time(value: object) -> datetime:
    """Parse an ISO timestamp with a time zone and convert it to UTC; raises ValueError for
    anything else.
    """
    if not isinstance(value, str):
        raise ValueError("observed_at must be an ISO timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("historical timestamp must be timezone-aware")
    return parsed.astimezone(UTC)


def build_aggregate(rows: Iterable[dict[str, object]], *, cutoff: datetime) -> dict[str, object]:
    """Build the "typical day" table (the aggregate) from many past observations.

    Steps: skip invalid rows, rows fetched after the cutoff, and rows observed after they were
    fetched; remove duplicates (if two versions of the same reading disagree, drop it). Then group
    by lot, weekday and 10-minute time slot. In each group, every date gets one vote and the most
    common status wins (a tie goes to AVAILABLE). The result also stores how many observations and
    dates are behind each profile, and a SHA-256 checksum. It is marked research-only.
    """
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("cutoff must be timezone-aware")
    dedup: dict[tuple[str, str, str], dict[str, object]] = {}
    conflicts: set[tuple[str, str, str]] = set()
    for row in rows:
        lot_id = str(row.get("lot_id", ""))
        status = str(row.get("status", "UNKNOWN"))
        observed_at = _parse_time(row.get("observed_at"))
        fetched_at = _parse_time(row.get("fetched_at"))
        if not lot_id or status not in VALID or observed_at > fetched_at or fetched_at > cutoff:
            continue
        key = (lot_id, observed_at.isoformat(), str(row.get("source", "unknown")))
        prior = dedup.get(key)
        if prior is None:
            dedup[key] = {
                **row,
                "observed_at": observed_at.isoformat(),
                "fetched_at": fetched_at.isoformat(),
            }
        elif str(row.get("fetched_at")) > str(prior.get("fetched_at")):
            dedup[key] = {
                **row,
                "observed_at": observed_at.isoformat(),
                "fetched_at": fetched_at.isoformat(),
            }
        elif str(row.get("status")) != str(prior.get("status")) and str(
            row.get("fetched_at")
        ) == str(prior.get("fetched_at")):
            conflicts.add(key)

    for conflict_key in conflicts:
        dedup.pop(conflict_key, None)

    buckets: dict[tuple[str, int, int], dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    latest: dict[tuple[str, int, int], datetime] = {}
    for row in dedup.values():
        observed = datetime.fromisoformat(str(row["observed_at"]))
        bucket = (observed.minute // 10) * 10
        bucket_key = (str(row["lot_id"]), observed.weekday(), bucket + observed.hour * 60)
        status = str(row["status"])
        buckets[bucket_key][status].add(f"{observed.date()}:{observed.isoformat()}")
        latest[bucket_key] = max(latest.get(bucket_key, observed), observed)
    profiles = []
    for (lot_id, weekday, minute), statuses in sorted(buckets.items()):
        valid = {k: v for k, v in statuses.items() if k in {"AVAILABLE", "LIMITED", "FULL"}}
        if not valid:
            continue
        # Day-balanced descriptive status: one vote per date, then majority.
        winner = max(
            valid,
            key=lambda status: (
                len({item.split(":", 1)[0] for item in valid[status]}),
                status == "AVAILABLE",
            ),
        )
        profiles.append(
            {
                "lot_id": lot_id,
                "weekday": weekday,
                "minute_bucket": minute,
                "status": winner,
                "status_counts": {k: len(v) for k, v in sorted(valid.items())},
                "unique_observations": sum(len(v) for v in valid.values()),
                "distinct_dates": len(
                    {item.split(":", 1)[0] for values in valid.values() for item in values}
                ),
                "latest_evidence_timestamp": latest[(lot_id, weekday, minute)].isoformat(),
            }
        )
    artifact = {
        "schema": "historical_availability_aggregate_v1",
        "cutoff": cutoff.astimezone(UTC).isoformat(),
        "profiles": profiles,
        "source": "approved_s3_observations",
        "research_only": True,
    }
    encoded = json.dumps(artifact, sort_keys=True, separators=(",", ":")).encode()
    artifact["sha256"] = hashlib.sha256(encoded).hexdigest()
    return artifact


# Real observations only speak for the hours near where they were seen: a profile seen at
# 22:00 says nothing about 10:00, so the nearest profile is used only within this distance.
MAX_BUCKET_DISTANCE_MINUTES = 60


def lookup_profile(
    artifact: dict[str, object],
    *,
    lot_id: str,
    target_at: datetime,
    max_bucket_distance_minutes: int | None = MAX_BUCKET_DISTANCE_MINUTES,
) -> HistoricalEvidence | None:
    """Find the typical status of a lot for a target time.

    It takes the profile of the same weekday whose 10-minute slot is closest to the target time, but
    only if it is within 60 minutes. The weekday and time are taken in UTC. Returns None if the lot
    has no profile, the slot is too far away, or the time has no timezone.
    """
    profiles = artifact.get("profiles", [])
    if not isinstance(profiles, list) or target_at.tzinfo is None:
        return None
    local = target_at.astimezone(UTC)
    candidates = [
        p
        for p in profiles
        if isinstance(p, dict) and p.get("lot_id") == lot_id and p.get("weekday") == local.weekday()
    ]
    if not candidates:
        return None
    target_bucket = (local.minute // 10) * 10 + local.hour * 60
    nearest = min(candidates, key=lambda p: abs(int(p.get("minute_bucket", 0)) - target_bucket))
    if (
        max_bucket_distance_minutes is not None
        and abs(int(nearest.get("minute_bucket", 0)) - target_bucket) > max_bucket_distance_minutes
    ):
        return None
    return HistoricalEvidence(
        str(nearest["status"]),
        "lot_history",
        datetime.fromisoformat(str(nearest["latest_evidence_timestamp"])),
        int(nearest["unique_observations"]),
        int(nearest["distinct_dates"]),
        synthetic=nearest.get("synthetic") is True,
    )
