"""Fail closed until real chronological validation is available."""

from datetime import UTC, datetime
from math import isfinite

# Minimum distinct weekday types (0=Mon … 6=Sun) required in training data.
MIN_WEEKDAY_TYPES = 7

# Minimum calendar days of real observations before production activation.
MIN_TRAINING_DAYS = 28  # 4 weeks

# Minimum fraction of (lot, weekday, hour) slots that must have at least one
# valid non-UNKNOWN observation.  Guards against sparse coverage (M6).
MIN_HOURLY_COVERAGE_FRACTION = 0.70


def _number_in_range(value: object, minimum: float, maximum: float) -> bool:
    """True when the value is a real int or float (not a bool), finite, and between `minimum` and
    `maximum`.
    """
    return (
        type(value) in (int, float)
        and isinstance(value, int | float)
        and minimum <= value <= maximum
        and isfinite(value)
    )


def _count_at_least(value: object, minimum: int) -> bool:
    """True when the value is an int (not a bool) and at least `minimum`."""
    return type(value) is int and isinstance(value, int) and value >= minimum


def release_gate_failures(report: dict) -> list[str]:
    """Return a list of the reasons why a validation report does not pass the release gate (empty list
    = passes).

    The checks are: real data (not synthetic), a chronological hold-out test, independent review, at
    least 15% better than the baseline, calibration verified, all 7 weekdays in the training data,
    at least 28 training days, and at least 70% of the hours covered.

    These checks only read the report's fields. They cannot prove the data or the model file is
    genuine, so the report must come from a trusted, independent review.
    """
    checks = (
        ("real_data_required", report.get("synthetic_only") is False),
        ("chronological_holdout_required", report.get("chronological_holdout") is True),
        ("independent_review_required", report.get("independent_review") is True),
        (
            "baseline_improvement_below_threshold_or_invalid",
            _number_in_range(report.get("baseline_improvement"), 0.15, 1.0),
        ),
        ("calibration_review_required", report.get("calibration_verified") is True),
        (
            "all_seven_training_weekdays_required",
            _count_at_least(report.get("training_weekdays_covered"), MIN_WEEKDAY_TYPES)
            and report.get("training_weekdays_covered") == 7,
        ),
        (
            "insufficient_training_days",
            _count_at_least(report.get("training_days_covered"), MIN_TRAINING_DAYS),
        ),
        (
            "insufficient_or_invalid_hourly_coverage",
            _number_in_range(
                report.get("hourly_coverage_fraction"), MIN_HOURLY_COVERAGE_FRACTION, 1.0
            ),
        ),
    )
    return [reason for reason, passed in checks if not passed]


def release_gate(report: dict) -> bool:
    """Return True only if every release check passes. If any check fails or is missing, return False
    ("fail closed").
    """
    return not release_gate_failures(report)


def local_response(report: dict) -> dict:
    """Build the response for the local environment.

    It never returns a probability or an occupancy percentage. The status is "eligible_for_review"
    only if the release gate passes, otherwise "experimental".
    """
    if not release_gate(report):
        return {
            "status": "experimental",
            "availability_probability": None,
            "occupancy_percent": None,
        }
    return {
        "status": "eligible_for_review",
        "availability_probability": None,
        "occupancy_percent": None,
    }


def validate_observation(
    lot_id: str, observed_at: datetime, status: str, now: datetime | None = None
) -> list[str]:
    """Check one observation and return a list of error messages (an empty list means it is valid).

    It reports an empty lot id, an observation time in the future, and a status that is not one of
    the known statuses (English or Hebrew). Observations with any error must be rejected before they
    are stored.
    """
    errors: list[str] = []
    if not lot_id or not lot_id.strip():
        errors.append("lot_id is empty")
    now = now if now is not None else datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=UTC)
    if observed_at > now:
        errors.append(f"observed_at {observed_at.isoformat()} is in the future")
    if status not in {
        "AVAILABLE",
        "LIMITED",
        "FULL",
        "CLOSED",
        "UNKNOWN",
        "\u05e4\u05e0\u05d5\u05d9",
        "\u05de\u05e2\u05d8",
        "\u05de\u05dc\u05d0",
        "\u05e1\u05d2\u05d5\u05e8",
        "\u05e4\u05e2\u05d9\u05dc",
    }:
        errors.append("status is invalid")
    return errors
