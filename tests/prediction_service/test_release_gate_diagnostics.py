import pytest

from services.prediction_service.validation import (
    local_response,
    release_gate,
    release_gate_failures,
)


@pytest.fixture
def eligible_report() -> dict:
    return {
        "synthetic_only": False,
        "chronological_holdout": True,
        "independent_review": True,
        "baseline_improvement": 0.15,
        "calibration_verified": True,
        "training_weekdays_covered": 7,
        "training_days_covered": 28,
        "hourly_coverage_fraction": 0.70,
    }


def test_all_minimum_thresholds_pass_without_returning_a_probability(eligible_report: dict) -> None:
    assert release_gate_failures(eligible_report) == []
    assert release_gate(eligible_report)
    assert local_response(eligible_report)["availability_probability"] is None


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("synthetic_only", True, "real_data_required"),
        ("synthetic_only", 0, "real_data_required"),
        ("chronological_holdout", False, "chronological_holdout_required"),
        ("independent_review", False, "independent_review_required"),
        ("calibration_verified", False, "calibration_review_required"),
        ("baseline_improvement", 0.1499, "baseline_improvement_below_threshold_or_invalid"),
        ("baseline_improvement", float("nan"), "baseline_improvement_below_threshold_or_invalid"),
        ("baseline_improvement", 1.01, "baseline_improvement_below_threshold_or_invalid"),
        ("training_weekdays_covered", 6, "all_seven_training_weekdays_required"),
        ("training_weekdays_covered", 8, "all_seven_training_weekdays_required"),
        ("training_days_covered", 27, "insufficient_training_days"),
        ("training_days_covered", 28.0, "insufficient_training_days"),
        ("hourly_coverage_fraction", 0.6999, "insufficient_or_invalid_hourly_coverage"),
        ("hourly_coverage_fraction", float("inf"), "insufficient_or_invalid_hourly_coverage"),
        ("hourly_coverage_fraction", True, "insufficient_or_invalid_hourly_coverage"),
    ],
)
def test_each_blocker_is_reported(
    eligible_report: dict, field: str, value: object, reason: str
) -> None:
    report = {**eligible_report, field: value}
    assert release_gate_failures(report) == [reason]
    assert not release_gate(report)
    assert local_response(report)["status"] == "experimental"
    assert local_response(report)["availability_probability"] is None


def test_all_missing_fields_fail_closed() -> None:
    assert len(release_gate_failures({})) == 8
    assert not release_gate({})


def test_multiple_blockers_are_not_hidden_by_first_failure(eligible_report: dict) -> None:
    report = {**eligible_report, "training_days_covered": 7, "hourly_coverage_fraction": 0.573}
    assert release_gate_failures(report) == [
        "insufficient_training_days",
        "insufficient_or_invalid_hourly_coverage",
    ]
    assert not release_gate(report)
