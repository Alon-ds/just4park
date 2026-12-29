"""Point-in-time outcome matching and metrics for real prospective forecasts."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from math import log
from typing import cast

OUTCOME_TOLERANCE_SECONDS = 300
EVALUATION_HORIZONS_MINUTES = (10, 30, 60, 120, 180, 360, 720, 1440, 2880)
_BINARY_OUTCOMES = {"AVAILABLE": True, "FULL": False, "CLOSED": False}


def match_outcome(
    target_at: datetime,
    observations: Iterable[dict[str, object]],
    *,
    tolerance_seconds: int = OUTCOME_TOLERANCE_SECONDS,
) -> dict[str, object] | None:
    """Find the real result to compare with a forecast made for `target_at`.

    It picks the observation closest to the target time (within the tolerance, 5 minutes by default)
    that came from a live or camera source and was fetched at or after the target. If two are
    equally close, the earlier fetch wins. Readings collected before the target are ignored, even if
    their observed time falls inside the window. Returns None if nothing matches.
    """
    if target_at.tzinfo is None or tolerance_seconds < 0:
        raise ValueError("target timestamp must be aware and tolerance nonnegative")
    target = target_at.astimezone(UTC)
    candidates = []
    for observation in observations:
        observed_at = observation.get("observed_at")
        fetched_at = observation.get("fetched_at")
        status = observation.get("status")
        provenance = observation.get("source")
        if (
            not isinstance(observed_at, datetime)
            or not isinstance(fetched_at, datetime)
            or observed_at.tzinfo is None
            or fetched_at.tzinfo is None
            or provenance not in {"live", "cv"}
            or not isinstance(status, str)
        ):
            continue
        observed_utc, fetched_utc = observed_at.astimezone(UTC), fetched_at.astimezone(UTC)
        offset = int((observed_utc - target).total_seconds())
        if (
            abs(offset) <= tolerance_seconds
            and fetched_utc >= target
            and observed_utc <= fetched_utc
        ):
            cycle_id = observation.get("collection_cycle_id")
            candidates.append(
                (
                    abs(offset),
                    fetched_utc,
                    observed_utc,
                    offset,
                    status.upper(),
                    provenance,
                    cycle_id,
                )
            )
    if not candidates:
        return None
    _, fetched_at, observed_at, offset, status, provenance, cycle_id = min(
        candidates, key=lambda item: (item[0], item[1])
    )
    return {
        "actual_status": status,
        "actual_binary_outcome": _BINARY_OUTCOMES.get(status),
        "actual_observed_at": observed_at,
        "actual_fetched_at": fetched_at,
        "matching_quality": "exact" if offset == 0 else "within_tolerance",
        "matching_offset_seconds": offset,
        "source_provenance": provenance,
        "collection_cycle_id": cycle_id,
    }


def _cohort_metrics(
    pairs: list[tuple[float, int]],
    *,
    persistence: list[float] | None = None,
    historical: list[float] | None = None,
) -> dict[str, object]:
    """Calculate the quality scores for a group of (forecast probability, real outcome) pairs.

    The scores are: Brier score, log loss, PR-AUC, balanced accuracy, calibration error, false-
    availability and false-unavailability rates, and skill compared with the "same as now" and
    historical baselines. An empty group gives all None.
    """
    count = len(pairs)
    if not count:
        return {
            "sample_count": 0,
            "positive_rate": None,
            "brier_score": None,
            "log_loss": None,
            "pr_auc": None,
            "balanced_accuracy": None,
            "calibration_error": None,
            "false_availability_rate": None,
            "false_unavailability_rate": None,
            "forecast_coverage": None,
            "outcome_matching_coverage": None,
            "brier_skill_vs_persistence": None,
            "brier_skill_vs_historical": None,
        }
    brier = sum((p - y) ** 2 for p, y in pairs) / count
    logloss = (
        -sum(
            y * log(min(max(p, 1e-15), 1 - 1e-15))
            + (1 - y) * log(1 - min(max(p, 1e-15), 1 - 1e-15))
            for p, y in pairs
        )
        / count
    )
    ece = 0.0
    for index in range(10):
        bucket = [
            (p, y)
            for p, y in pairs
            if index / 10 <= p < (index + 1) / 10 or (index == 9 and p == 1)
        ]
        if bucket:
            ece += (
                len(bucket)
                / count
                * abs(
                    sum(p for p, _ in bucket) / len(bucket)
                    - sum(y for _, y in bucket) / len(bucket)
                )
            )
    positives = sum(y for _, y in pairs)
    negatives = count - positives
    pr_auc = None
    if positives and negatives:
        ranked = sorted(pairs, key=lambda pair: pair[0], reverse=True)
        curve = [(0.0, 1.0)]
        true_positive = false_positive = 0
        index = 0
        while index < len(ranked):
            threshold = ranked[index][0]
            end = index
            while end < len(ranked) and ranked[end][0] == threshold:
                true_positive += ranked[end][1]
                false_positive += 1 - ranked[end][1]
                end += 1
            curve.append(
                (true_positive / positives, true_positive / (true_positive + false_positive))
            )
            index = end
        pr_auc = sum(
            (recall2 - recall1) * (precision1 + precision2) / 2
            for (recall1, precision1), (recall2, precision2) in zip(curve, curve[1:], strict=False)
        )
    predicted_positive = [(p, y) for p, y in pairs if p >= 0.5]
    predicted_negative = [(p, y) for p, y in pairs if p < 0.5]
    sensitivity = sum(y for _, y in predicted_positive) / positives if positives else None
    specificity = sum(1 - y for _, y in predicted_negative) / negatives if negatives else None
    balanced_accuracy = (
        (sensitivity + specificity) / 2
        if sensitivity is not None and specificity is not None
        else None
    )

    def baseline_skill(values: list[float] | None) -> float | None:
        """Brier skill versus a baseline: 1 - model Brier / baseline Brier (above 0 beats the baseline). None when the baseline is missing, the wrong size, or perfect."""
        if values is None or len(values) != count:
            return None
        baseline = sum((p - y) ** 2 for p, (_, y) in zip(values, pairs, strict=True)) / count
        return 1 - brier / baseline if baseline > 0 else None

    return {
        "sample_count": count,
        "positive_rate": positives / count,
        "brier_score": brier,
        "log_loss": logloss,
        "pr_auc": pr_auc,
        "balanced_accuracy": balanced_accuracy,
        "calibration_error": ece,
        "false_availability_rate": (
            sum(1 - y for _, y in predicted_positive) / len(predicted_positive)
            if predicted_positive
            else None
        ),
        "false_unavailability_rate": (
            sum(y for _, y in predicted_negative) / len(predicted_negative)
            if predicted_negative
            else None
        ),
        "forecast_coverage": None,
        "outcome_matching_coverage": None,
        "brier_skill_vs_persistence": baseline_skill(persistence),
        "brier_skill_vs_historical": baseline_skill(historical),
    }


def _evaluation_horizons(rows: list[dict[str, object]]) -> tuple[int, ...]:
    """The horizons in minutes to evaluate: the standard ones plus any extra positive horizon found
    in the rows.
    """
    horizons = set(EVALUATION_HORIZONS_MINUTES)
    for row in rows:
        value = row.get("model_horizon_minutes", row.get("horizon_minutes"))
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            horizons.add(value)
    return tuple(sorted(horizons))


def evaluate_horizon_rows(rows: Iterable[dict[str, object]]) -> list[dict[str, object]]:
    """Score the forecasts for each horizon and return one result row per horizon.

    Only real, binary, fully known outcomes are scored. Forecasts that are too recent to have an
    outcome yet, and LIMITED results, are left out.
    """
    materialized = list(rows)
    output = []
    for horizon in _evaluation_horizons(materialized):
        cohort = [
            row
            for row in materialized
            if row.get("model_horizon_minutes", row.get("horizon_minutes")) == horizon
            and row.get("source", row.get("source_provenance"))
            in {
                "experimental_v1",
                "validated_model",
                "manifest_declared_real_gis_training_candidates",
            }
        ]
        pairs = []
        persistence = []
        historical = []
        issued = 0
        matched = 0
        for row in cohort:
            probability = row.get("probability_available", row.get("experimental_probability"))
            outcome = row.get("outcome_available", row.get("actual_binary_outcome"))
            if isinstance(probability, int | float) and 0 <= probability <= 1:
                issued += 1
            if isinstance(row.get("actual_observed_at"), datetime):
                matched += 1
            if outcome not in (True, False):
                continue
            if not isinstance(probability, int | float) or not 0 <= probability <= 1:
                continue
            pairs.append((float(probability), int(cast(bool, outcome))))
            persistence_probability = row.get("persistence_probability")
            if isinstance(persistence_probability, int | float):
                persistence.append(float(persistence_probability))
            historical_probability = row.get("historical_probability")
            if isinstance(historical_probability, int | float):
                historical.append(float(historical_probability))
        metrics = _cohort_metrics(
            pairs,
            persistence=persistence if len(persistence) == len(pairs) else None,
            historical=historical if len(historical) == len(pairs) else None,
        )
        metrics["forecast_coverage"] = issued / len(cohort) if cohort else None
        metrics["outcome_matching_coverage"] = matched / issued if issued else None
        output.append(
            {
                "model_horizon_minutes": horizon,
                "model_version": ",".join(
                    sorted(
                        {str(row["model_version"]) for row in cohort if row.get("model_version")}
                    )
                )
                or None,
                **metrics,
            }
        )
    return output


def evaluate_breakdowns(
    rows: Iterable[dict[str, object]],
    *,
    dimensions: tuple[str, ...] = (
        "lot_id",
        "current_occupancy",
        "target_local_hour",
        "target_day_type",
        "fallback_level",
    ),
) -> list[dict[str, object]]:
    """Score the forecasts again, split into groups: by lot, by status, by local time and day type, and
    by fallback level.

    This shows where the model is good or bad.
    """
    materialized = [
        row
        for row in rows
        if row.get("source")
        in {"experimental_v1", "validated_model", "manifest_declared_real_gis_training_candidates"}
    ]
    horizons = _evaluation_horizons(materialized)
    output: list[dict[str, object]] = []
    for dimension in dimensions:
        values = sorted(
            {str(row.get(dimension, "unknown")) for row in materialized},
            key=lambda value: (value == "None", value),
        )
        for value in values:
            for horizon in horizons:
                cohort = [
                    row
                    for row in materialized
                    if str(row.get(dimension, "unknown")) == value
                    and row.get("model_horizon_minutes", row.get("horizon_minutes")) == horizon
                ]
                pairs: list[tuple[float, int]] = []
                persistence: list[float] = []
                historical: list[float] = []
                issued = 0
                matched = 0
                for row in cohort:
                    probability = row.get(
                        "probability_available", row.get("experimental_probability")
                    )
                    outcome = row.get("outcome_available", row.get("actual_binary_outcome"))
                    if isinstance(probability, int | float) and 0 <= probability <= 1:
                        issued += 1
                    if isinstance(row.get("actual_observed_at"), datetime):
                        matched += 1
                    if (
                        outcome not in (True, False)
                        or not isinstance(probability, int | float)
                        or not 0 <= probability <= 1
                    ):
                        continue
                    pairs.append((float(probability), int(cast(bool, outcome))))
                    persistence_probability = row.get("persistence_probability")
                    if isinstance(persistence_probability, int | float):
                        persistence.append(float(persistence_probability))
                    historical_probability = row.get("historical_probability")
                    if isinstance(historical_probability, int | float):
                        historical.append(float(historical_probability))
                metrics = _cohort_metrics(
                    pairs,
                    persistence=persistence if len(persistence) == len(pairs) else None,
                    historical=historical if len(historical) == len(pairs) else None,
                )
                metrics["forecast_coverage"] = issued / len(cohort) if cohort else None
                metrics["outcome_matching_coverage"] = matched / issued if issued else None
                output.append(
                    {
                        "dimension": dimension,
                        "value": value,
                        "model_horizon_minutes": horizon,
                        "model_version": ",".join(
                            sorted(
                                {
                                    str(row["model_version"])
                                    for row in cohort
                                    if row.get("model_version")
                                }
                            )
                        )
                        or None,
                        **metrics,
                    }
                )
    return output
