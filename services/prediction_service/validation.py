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
    return (
        type(value) in (int, float)
        and isinstance(value, int | float)
        and minimum <= value <= maximum
        and isfinite(value)
    )


def _count_at_least(value: object, minimum: int) -> bool:
    return type(value) is int and isinstance(value, int) and value >= minimum


def release_gate(report: dict) -> bool:
    """Return True only when ALL conditions for production activation are met.

    Fails closed: any missing or False condition blocks production use.
    Synthetic-only results are permanently blocked.
    """
    return (
        report.get("synthetic_only") is False
        and report.get("chronological_holdout") is True
        and report.get("independent_review") is True
        and _number_in_range(report.get("baseline_improvement"), 0.15, 1.0)
        and report.get("calibration_verified") is True
        and _count_at_least(report.get("training_weekdays_covered"), MIN_WEEKDAY_TYPES)
        and report.get("training_weekdays_covered") == 7
        and _count_at_least(report.get("training_days_covered"), MIN_TRAINING_DAYS)
        and _number_in_range(
            report.get("hourly_coverage_fraction"), MIN_HOURLY_COVERAGE_FRACTION, 1.0
        )
    )


def local_response(report: dict) -> dict:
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
    """Return a list of validation error strings; empty list = valid.

    Callers must reject observations with any errors before ingestion (M3).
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
