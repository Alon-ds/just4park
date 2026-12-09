"""Per-horizon evaluation summaries for matured, real shadow outcomes."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from math import log

from services.prediction_service.serving import SUPPORTED_MODEL_HORIZONS_MINUTES

OUTCOME_TOLERANCE_SECONDS = 300
_BINARY_OUTCOMES = {"AVAILABLE": True, "FULL": False, "CLOSED": False}


def match_outcome(
    target_at: datetime,
    observations: Iterable[dict[str, object]],
    *,
    tolerance_seconds: int = OUTCOME_TOLERANCE_SECONDS,
) -> dict[str, object] | None:
    """Choose the nearest eligible real observation; ties go to the earlier fetch."""
    candidates = []
    for observation in observations:
        observed_at = observation.get("observed_at")
        fetched_at = observation.get("fetched_at")
        status = observation.get("status")
        provenance = observation.get("source")
        if (
            not isinstance(observed_at, datetime)
            or not isinstance(fetched_at, datetime)
            or provenance not in {"live", "cv"}
            or not isinstance(status, str)
        ):
            continue
        offset = int((observed_at - target_at).total_seconds())
        if abs(offset) <= tolerance_seconds:
            candidates.append((abs(offset), fetched_at, observed_at, offset, status, provenance))
    if not candidates:
        return None
    _, fetched_at, observed_at, offset, status, provenance = min(candidates)
    return {
        "actual_status": status,
        "actual_binary_outcome": _BINARY_OUTCOMES.get(status),
        "actual_observed_at": observed_at,
        "actual_fetched_at": fetched_at,
        "matching_quality": "exact" if offset == 0 else "within_tolerance",
        "matching_offset_seconds": offset,
        "source_provenance": provenance,
    }


def evaluate_horizon_rows(rows: Iterable[dict[str, object]]) -> list[dict[str, object]]:
    """Calculate proper scores and calibration from matured binary outcomes only."""
    materialized = [row for row in rows if row.get("outcome_available") in (True, False)]
    output: list[dict[str, object]] = []
    for horizon in SUPPORTED_MODEL_HORIZONS_MINUTES:
        cohort = [
            row
            for row in materialized
            if row.get("model_horizon_minutes") == horizon
            and row.get("source") in {"validated_model", "real_occupancy_persistence"}
        ]
        if not cohort:
            output.append(
                {
                    "model_horizon_minutes": horizon,
                    "model_version": None,
                    "sample_count": 0,
                    "positive_rate": None,
                    "brier_score": None,
                    "log_loss": None,
                    "pr_auc": None,
                    "calibration_error": None,
                    "false_availability_rate": None,
                }
            )
            continue
        pairs: list[tuple[float, int]] = []
        for row in cohort:
            probability = row.get("probability_available")
            outcome = row.get("outcome_available")
            if (
                isinstance(probability, int | float)
                and 0 <= probability <= 1
                and isinstance(outcome, bool)
            ):
                pairs.append((float(probability), int(outcome)))
        if not pairs:
            continue
        brier = sum((p - y) ** 2 for p, y in pairs) / len(pairs)
        clipped = [min(max(p, 1e-15), 1 - 1e-15) for p, _ in pairs]
        logloss = -sum(
            y * log(p) + (1 - y) * log(1 - p) for p, (_, y) in zip(clipped, pairs, strict=False)
        ) / len(pairs)
        # Ten fixed bins. This is expected calibration error, not a calibrated model itself.
        ece = 0.0
        for index in range(10):
            lower, upper = index / 10, (index + 1) / 10
            bucket = [(p, y) for p, y in pairs if lower <= p < upper or (index == 9 and p == 1.0)]
            if bucket:
                ece += (
                    len(bucket)
                    / len(pairs)
                    * abs(
                        sum(p for p, _ in bucket) / len(bucket)
                        - sum(y for _, y in bucket) / len(bucket)
                    )
                )
        positive_count = sum(y for _, y in pairs)
        negative_count = len(pairs) - positive_count
        if positive_count and negative_count:
            ranked = sorted(pairs, key=lambda pair: pair[0], reverse=True)
            precision_recall: list[tuple[float, float]] = [(0.0, 1.0)]
            tp = fp = 0
            index = 0
            while index < len(ranked):
                threshold = ranked[index][0]
                end = index
                while end < len(ranked) and ranked[end][0] == threshold:
                    tp += ranked[end][1]
                    fp += 1 - ranked[end][1]
                    end += 1
                precision_recall.append((tp / positive_count, tp / (tp + fp)))
                index = end
            pr_auc = sum(
                (r2 - r1) * (p1 + p2) / 2
                for (r1, p1), (r2, p2) in zip(precision_recall, precision_recall[1:], strict=False)
            )
        else:
            pr_auc = None
        false_availability = sum(p >= 0.5 and y == 0 for p, y in pairs) / max(
            sum(p >= 0.5 for p, _ in pairs), 1
        )
        output.append(
            {
                "model_horizon_minutes": horizon,
                "model_version": ",".join(
                    sorted(
                        {str(row["model_version"]) for row in cohort if row.get("model_version")}
                    )
                ),
                "sample_count": len(pairs),
                "positive_rate": positive_count / len(pairs),
                "brier_score": brier,
                "log_loss": logloss,
                "pr_auc": pr_auc,
                "calibration_error": ece,
                "false_availability_rate": false_availability,
            }
        )
    return output
