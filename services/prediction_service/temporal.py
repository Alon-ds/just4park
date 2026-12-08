"""Shared point-in-time availability checks for prediction data."""

from datetime import UTC, datetime


def observation_known_as_of(
    observed_at: datetime | None,
    fetched_at: datetime | None,
    cutoff: datetime,
) -> bool:
    """Return whether a source observation was available by an aware cutoff.

    Missing or naive timestamps and impossible source chronology fail closed.
    Comparisons use UTC instants, so equivalent offsets and DST folds are handled
    consistently across preparation, audit and historical evaluation.
    """
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("cutoff must be timezone-aware")
    if (
        observed_at is None
        or fetched_at is None
        or observed_at.tzinfo is None
        or observed_at.utcoffset() is None
        or fetched_at.tzinfo is None
        or fetched_at.utcoffset() is None
    ):
        return False
    observed_utc = observed_at.astimezone(UTC)
    fetched_utc = fetched_at.astimezone(UTC)
    cutoff_utc = cutoff.astimezone(UTC)
    return observed_utc <= fetched_utc <= cutoff_utc
