"""Data preparation pipeline: raw observations → validated → deduplicated → eligible lots.

All operations are read-only against the source data; deduplication is done
in memory and never deletes database records (I1).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from services.prediction_service.validation import validate_observation


@dataclass
class RawObservation:
    """A raw lot reading as received: lot id, observation time, status, source and the GIS record
    id (UniqueId from layer 970).
    """

    lot_id: str
    observed_at: datetime
    status: str
    source: str = ""
    gis_timestamp: str = ""  # UniqueId field from GIS layer 970


@dataclass
class AuditReport:
    """Read-only DB audit result (recalculated fresh each call)."""

    total_snapshots: int = 0
    unique_observations: int = 0
    duplicate_observations: int = 0
    conflicting_observations: int = 0
    rejected_future: int = 0
    rejected_invalid: int = 0
    valid_availability_observations: int = 0
    eligible_lots: int = 0
    permanently_unknown_lots: int = 0
    days_covered: int = 0
    weekday_types_covered: int = 0
    lot_hour_slots_total: int = 0
    lot_hour_slots_with_data: int = 0
    hourly_coverage_fraction: float = 0.0
    max_outage_gap_seconds: float = 0.0
    gaps_over_60min: int = 0
    errors: list[str] = field(default_factory=list)


def deduplicate(observations: Sequence[RawObservation]) -> list[RawObservation]:
    """Return the observations with duplicates removed (one per lot, time and provider record).

    Two rows are the same record if their lot, timestamp, source and GIS timestamp match. If they
    report different statuses, the first one is kept. The original data is not touched; only the in-
    memory list is filtered.
    """
    seen: set[tuple[str, datetime, str, str]] = set()
    result: list[RawObservation] = []
    for obs in observations:
        key = (obs.lot_id, obs.observed_at, obs.source, obs.gis_timestamp)
        if key not in seen:
            seen.add(key)
            result.append(obs)
    return result


def validate_all(
    observations: Sequence[RawObservation],
    now: datetime | None = None,
) -> tuple[list[RawObservation], list[str]]:
    """Check every observation and return (valid_observations, error_messages).

    Observations that are in the future, or have an empty lot id or status, are rejected. The
    original list is not changed.
    """
    if now is None:
        now = datetime.now(UTC)
    valid: list[RawObservation] = []
    errors: list[str] = []
    for obs in observations:
        obs_errors = validate_observation(obs.lot_id, obs.observed_at, obs.status, now=now)
        if obs_errors:
            errors.extend(f"{obs.lot_id}@{obs.observed_at}: {e}" for e in obs_errors)
        else:
            valid.append(obs)
    return valid, errors


_EXCLUDABLE_STATUSES = {
    "\u05e4\u05e2\u05d9\u05dc",  # active/unknown
    "",
}


def eligible_lot_ids(observations: Sequence[RawObservation]) -> set[str]:
    """Return the ids of lots that have at least one usable status (not UNKNOWN, not "active", not
    empty).

    The list is calculated from the data each time, never hard-coded.
    """
    has_valid: set[str] = set()
    for obs in observations:
        if obs.status not in ("UNKNOWN", *_EXCLUDABLE_STATUSES):
            has_valid.add(obs.lot_id)
    return has_valid


def audit(
    observations: Sequence[RawObservation],
    now: datetime | None = None,
) -> AuditReport:
    """Build a fresh data-quality report (AuditReport) from a list of observations.

    It is read-only. All numbers are recalculated on every call. If the list is empty, the report
    contains an error saying so.
    """
    if now is None:
        now = datetime.now(UTC)

    report = AuditReport(total_snapshots=len(observations))
    if not observations:
        report.errors.append("no observations provided")
        return report

    # Validation pass (M3)
    valid, errors = validate_all(observations, now)
    report.rejected_future = sum(1 for e in errors if "in the future" in e)
    report.rejected_invalid = len(errors) - report.rejected_future
    report.errors.extend(errors)

    # Deduplication (I1)
    provider_rows: dict[tuple[str, datetime, str, str], set[str]] = {}
    for observation in valid:
        key = (
            observation.lot_id,
            observation.observed_at,
            observation.source,
            observation.gis_timestamp,
        )
        provider_rows.setdefault(key, set()).add(observation.status)
    report.conflicting_observations = sum(
        len(statuses) - 1 for statuses in provider_rows.values() if len(statuses) > 1
    )
    deduped = deduplicate(valid)
    report.unique_observations = len(deduped)
    report.duplicate_observations = len(valid) - len(deduped)

    # Availability coverage
    valid_avail = [o for o in deduped if o.status not in ("UNKNOWN", *_EXCLUDABLE_STATUSES)]
    report.valid_availability_observations = len(valid_avail)

    # Lot eligibility (B1)
    all_lot_ids = {o.lot_id for o in deduped}
    eligible = eligible_lot_ids(deduped)
    report.eligible_lots = len(eligible)
    report.permanently_unknown_lots = len(all_lot_ids) - len(eligible)

    # Temporal coverage
    dates = {o.observed_at.astimezone(UTC).date() for o in deduped}
    report.days_covered = len(dates)
    weekdays = {o.observed_at.astimezone(UTC).weekday() for o in deduped}
    report.weekday_types_covered = len(weekdays)

    # Hourly slot coverage (M6): (lot_id, date, hour) slots
    all_slots: set[tuple[str, object, int]] = set()
    filled_slots: set[tuple[str, object, int]] = set()
    for obs in deduped:
        local = obs.observed_at.astimezone(UTC)
        slot = (obs.lot_id, local.date(), local.hour)
        all_slots.add(slot)
        if obs.status not in ("UNKNOWN", *_EXCLUDABLE_STATUSES):
            filled_slots.add(slot)
    report.lot_hour_slots_total = len(all_slots)
    report.lot_hour_slots_with_data = len(filled_slots)
    report.hourly_coverage_fraction = len(filled_slots) / len(all_slots) if all_slots else 0.0

    # Outage gap detection (I2 / M6): max gap between consecutive eligible observations per lot
    from itertools import groupby

    eligible_sorted = sorted(
        [o for o in deduped if o.lot_id in eligible],
        key=lambda o: (o.lot_id, o.observed_at),
    )
    max_gap = 0.0
    gaps_over_60 = 0
    for _, lot_obs in groupby(eligible_sorted, key=lambda o: o.lot_id):
        times = [o.observed_at for o in lot_obs]
        for i in range(1, len(times)):
            gap = (times[i] - times[i - 1]).total_seconds()
            if gap > max_gap:
                max_gap = gap
            if gap > 3600:
                gaps_over_60 += 1
    report.max_outage_gap_seconds = max_gap
    report.gaps_over_60min = gaps_over_60

    return report
