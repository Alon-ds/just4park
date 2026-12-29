"""Sanitized per-horizon readiness diagnostics; does not alter the release gate."""

from collections.abc import Mapping

from services.prediction_service.serving import SUPPORTED_MODEL_HORIZONS_MINUTES
from services.prediction_service.validation import release_gate, release_gate_failures


def readiness_by_horizon(
    reports: Mapping[int, Mapping[str, object]],
    evaluations: Mapping[int, Mapping[str, object]] | None = None,
) -> list[dict[str, object]]:
    """For each supported horizon (15, 30, 60, 120 minutes), report whether the model is ready for
    production.

    Each row contains: ready_for_production, the list of blocker codes (from
    `release_gate_failures`), and a few safe numbers (training days, hourly coverage, sample count
    and quality scores). It contains no secrets or raw data.
    """
    output: list[dict[str, object]] = []
    for horizon in SUPPORTED_MODEL_HORIZONS_MINUTES:
        report = reports.get(horizon, {})
        blockers = release_gate_failures(dict(report))
        evaluation = (evaluations or {}).get(horizon, {})
        output.append(
            {
                "model_horizon_minutes": horizon,
                "ready_for_production": bool(report) and release_gate(dict(report)),
                "blockers": sorted(set(blockers)),
                "model_version": evaluation.get("model_version"),
                "training_days_covered": report.get("training_days_covered"),
                "hourly_coverage_fraction": report.get("hourly_coverage_fraction"),
                "sample_count": evaluation.get("sample_count", 0),
                "brier_score": evaluation.get("brier_score"),
                "log_loss": evaluation.get("log_loss"),
                "pr_auc": evaluation.get("pr_auc"),
                "calibration_error": evaluation.get("calibration_error"),
                "false_availability_rate": evaluation.get("false_availability_rate"),
            }
        )
    return output
