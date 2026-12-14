"""Audit-only reproductions for confirmed Checkpoint 12B V1 defects."""

from datetime import UTC, datetime, timedelta

import pytest

from services.prediction_service.serving import PredictionRequest, predict_availability_batch
from services.prediction_service.v1 import (
    HistoricalParkingModel,
    HistoryEstimate,
    Observation,
    V1Config,
    estimate_history,
    predict_v1,
    round_horizon_minutes,
)
from services.shared.config import settings


def _obs(day: int, value: bool, *, weeks_ago: int = 0) -> Observation:
    at = datetime(2026, 12, day, 8, 10, tzinfo=UTC) - timedelta(weeks=weeks_ago)
    return Observation("lot", at, at, "AVAILABLE" if value else "FULL", value)


def test_one_minute_horizon_sweep_exposes_five_minute_boundary() -> None:
    assert [round_horizon_minutes(h) for h in range(16)] == [0, 0, 0, 0, 0, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 20]

    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    history = HistoryEstimate(None, 0, 0, None, None, 5, "research", None)
    before = predict_v1(
        historical=history,
        transition=None,
        issue_at=issue,
        arrival_at=issue + timedelta(minutes=4, seconds=59),
        current_status="AVAILABLE",
        current_source="live",
        current_observed_at=issue - timedelta(minutes=2),
        current_fetched_at=issue - timedelta(minutes=1),
    )
    at = predict_v1(
        historical=history,
        transition=None,
        issue_at=issue,
        arrival_at=issue + timedelta(minutes=5),
        current_status="AVAILABLE",
        current_source="live",
        current_observed_at=issue - timedelta(minutes=2),
        current_fetched_at=issue - timedelta(minutes=1),
    )
    assert before.base_probability == 1.0
    assert at.base_probability is None


@pytest.mark.parametrize(
    ("status", "expected"),
    [("AVAILABLE", 1.0), ("LIMITED", 1.0), ("FULL", 0.0), ("UNKNOWN", None), ("CLOSED", None)],
)
def test_immediate_status_matrix(status: str, expected: float | None) -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = predict_v1(
        historical=HistoryEstimate(None, 0, 0, None, None, 5, "research", None),
        transition=None,
        issue_at=issue,
        arrival_at=issue,
        current_status=status,
        current_source="live",
        current_observed_at=issue - timedelta(minutes=2),
        current_fetched_at=issue - timedelta(minutes=1),
    )
    assert result.base_probability == expected


def test_fresh_fetch_with_missing_observed_at_must_not_become_current_forecast() -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = predict_v1(
        historical=HistoryEstimate(None, 0, 0, None, None, 5, "research", None),
        transition=None,
        issue_at=issue,
        arrival_at=issue,
        current_status="AVAILABLE",
        current_source="live",
        current_observed_at=None,
        current_fetched_at=issue - timedelta(minutes=1),
    )
    assert result.base_probability is None


def test_future_observation_timestamp_must_not_be_used_for_immediate_status() -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = predict_v1(
        historical=HistoryEstimate(None, 0, 0, None, None, 5, "research", None),
        transition=None,
        issue_at=issue,
        arrival_at=issue,
        current_status="AVAILABLE",
        current_source="live",
        current_observed_at=issue + timedelta(minutes=1),
        current_fetched_at=issue - timedelta(minutes=1),
    )
    assert result.base_probability is None


def test_duplicate_observations_do_not_change_history_estimate() -> None:
    start = datetime(2026, 11, 4, 8, 10, tzinfo=UTC)
    rows = [
        Observation(
            "lot",
            start + timedelta(weeks=week),
            start + timedelta(weeks=week),
            "AVAILABLE" if value else "FULL",
            value,
        )
        for week, value in enumerate((True, True, True, False, False))
    ]
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    arrival = issue + timedelta(minutes=10)
    original = estimate_history(rows, "lot", arrival, issue, config=V1Config())
    duplicated = estimate_history(rows + [rows[0]], "lot", arrival, issue, config=V1Config())
    assert duplicated.sample_count == original.sample_count
    assert duplicated.probability == original.probability


@pytest.mark.parametrize("status,available", [("AVAILABLE", True), ("FULL", False)])
def test_six_hour_persistent_series_does_not_claim_one_effective_sample_per_row(
    status: str, available: bool
) -> None:
    rows = []
    for week, _day in enumerate((11, 18, 25, 2)):
        start = datetime(2026, 11, 11, 8, tzinfo=UTC) + timedelta(weeks=week)
        rows.extend(
            Observation(
                "lot",
                start + timedelta(minutes=10 * i),
                start + timedelta(minutes=10 * i),
                status,
                available,
            )
            for i in range(36)
        )
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = estimate_history(rows, "lot", issue + timedelta(minutes=10), issue)
    assert result.effective_sample_size is None or result.effective_sample_size < result.sample_count


def test_explicit_current_is_stale_flag_withholds_v1_transition(monkeypatch) -> None:
    observations = []
    for week in range(5):
        start = datetime(2026, 10, 28, 8, tzinfo=UTC) + timedelta(weeks=week)
        observations.extend(
            [
                Observation("lot", start, start, "FULL", False),
                Observation(
                    "lot",
                    start + timedelta(minutes=30),
                    start + timedelta(minutes=30),
                    "AVAILABLE",
                    True,
                ),
            ]
        )
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "experimental_preview")
    monkeypatch.setattr(settings, "PREDICTION_V1_PREVIEW_ENABLED", True)
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    model = HistoricalParkingModel(tuple(observations), "a" * 64, "1.0.0")
    request = PredictionRequest(
        "lot",
        issue,
        issue + timedelta(minutes=30),
        current_status="FULL",
        current_source="live",
        current_observed_at=issue - timedelta(days=2),
        current_is_stale=True,
        current_fetched_at=issue - timedelta(minutes=1),
    )
    result = predict_availability_batch([request], experimental_v1_model=model)["lot"]
    assert result.current_conditional_probability is None
