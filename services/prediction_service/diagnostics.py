"""Sanitized per-horizon readiness diagnostics; does not alter the release gate."""

from collections.abc import Mapping

from services.prediction_service.serving import SUPPORTED_MODEL_HORIZONS_MINUTES
from services.prediction_service.validation import release_gate

REQUIRED_REPORT_FIELDS = (
    "synthetic_only",
    "chronological_holdout",
    "independent_review",
    "baseline_improvement",
    "calibration_verified",
    "training_weekdays_covered",
    "training_days_covered",
    "hourly_coverage_fraction",
)


def readiness_by_horizon(
    reports: Mapping[int, Mapping[str, object]],
    evaluations: Mapping[int, Mapping[str, object]] | None = None,
) -> list[dict[str, object]]:
    """Return only safe metrics and blocker codes for each declared horizon."""
    output: list[dict[str, object]] = []
    for horizon in SUPPORTED_MODEL_HORIZONS_MINUTES:
        report = reports.get(horizon, {})
        blockers: list[str] = []
        if not report:
            blockers.extend(f"missing_{field}" for field in REQUIRED_REPORT_FIELDS)
        else:
            if report.get("synthetic_only") is not False:
                blockers.append("real_data_required")
            if report.get("chronological_holdout") is not True:
                blockers.append("chronological_holdout_required")
            if report.get("independent_review") is not True:
                blockers.append("independent_review_required")
            improvement = report.get("baseline_improvement")
            if not isinstance(improvement, int | float) or improvement < 0.15:
                blockers.append("baseline_improvement_below_0_15")
            if report.get("calibration_verified") is not True:
                blockers.append("calibration_not_verified")
            if report.get("training_weekdays_covered") != 7:
                blockers.append("all_weekday_types_required")
            training_days = report.get("training_days_covered")
            if not isinstance(training_days, int) or training_days < 28:
                blockers.append("training_days_below_28")
            coverage = report.get("hourly_coverage_fraction")
            if not isinstance(coverage, int | float) or coverage < 0.70:
                blockers.append("hourly_coverage_below_0_70")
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
