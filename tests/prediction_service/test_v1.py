from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from services.prediction_service.v1 import (
    CURRENT_OCCUPANCY_WEIGHT_ANCHORS,
    HistoricalParkingModel,
    HistoryEstimate,
    Observation,
    TransitionEstimate,
    V1Config,
    estimate_history,
    estimate_transition,
    historical_weight,
    predict_v1,
    round_horizon_minutes,
)


def test_rounds_exact_eta_half_up_and_preserves_the_arrival_in_prediction():
    assert round_horizon_minutes(7) == 10
    assert round_horizon_minutes(14) == 10
    assert round_horizon_minutes(15) == 20
    assert round_horizon_minutes(23) == 20
    assert round_horizon_minutes(27) == 30
    assert round_horizon_minutes(44) == 40
    assert round_horizon_minutes(58) == 60
    assert round_horizon_minutes(117) == 120
    assert round_horizon_minutes(183) == 180


@pytest.mark.parametrize("value", [-0.01, 2880.01])
def test_horizon_rounding_rejects_out_of_range_before_rounding(value):
    with pytest.raises(ValueError):
        round_horizon_minutes(value)


def test_horizon_rounding_zero_and_48_hour_boundary():
    assert round_horizon_minutes(0) == 0
    assert round_horizon_minutes(2880) == 2880
    assert round_horizon_minutes(2879.9) == 2880


def test_rounding_accounts_for_seconds_but_keeps_candidate_instant_across_midnight_and_dst():
    assert round_horizon_minutes((14 * 60 + 59) / 60) == 10
    assert round_horizon_minutes((15 * 60) / 60) == 20
    jerusalem = ZoneInfo("Asia/Jerusalem")
    issue = datetime(2026, 10, 24, 20, 50, tzinfo=UTC)
    arrival = datetime(2026, 10, 24, 21, 17, tzinfo=UTC)
    history = HistoryEstimate(None, 0, 0, None, None, 5, "research", None)
    result = predict_v1(
        historical=history,
        transition=None,
        issue_at=issue,
        arrival_at=arrival,
        current_status="AVAILABLE",
        current_source="live",
        current_observed_at=issue - timedelta(minutes=5),
        current_fetched_at=issue - timedelta(minutes=1),
    )
    assert result.exact_horizon_minutes == 27
    assert result.rounded_horizon_minutes == 30
    assert result.arrival_at == arrival
    assert arrival.astimezone(jerusalem).date() != issue.astimezone(jerusalem).date()
    before_fold = datetime(2026, 10, 24, 22, 50, tzinfo=UTC).astimezone(jerusalem)
    after_fold = datetime(2026, 10, 24, 23, 17, tzinfo=UTC).astimezone(jerusalem)
    assert before_fold.utcoffset() != after_fold.utcoffset()


def test_weight_anchors_and_interpolation_are_monotone():
    for horizon, expected in CURRENT_OCCUPANCY_WEIGHT_ANCHORS:
        assert historical_weight(horizon) == pytest.approx(1 - expected)
    weights = [historical_weight(h) for h in range(10, 181, 10)]
    assert weights == sorted(weights)
    assert historical_weight(180) == 1.0
    assert historical_weight(360) == 1.0


def test_history_requires_eligible_rows_and_refuses_weekend_extrapolation():
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    arrival = datetime(2026, 12, 12, 8, tzinfo=UTC)  # Saturday in Jerusalem
    rows = [_obs("lot", issue - timedelta(days=d), True, eligible=True) for d in range(1, 5)]
    result = estimate_history(
        rows,
        "lot",
        arrival,
        issue,
        config=V1Config(min_history_samples=4, min_history_days=3),
    )
    assert result.probability is None
    assert result.fallback_level == 5
    assert "weekend" in (result.unavailable_reason or "")


def test_history_uses_smoothed_lot_weekday_and_comparable_bucket():
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    arrival = datetime(2026, 12, 9, 8, 10, tzinfo=UTC)
    # Same local weekday/time bucket on four prior dates, with 3 available outcomes.
    rows = [
        _obs("lot", datetime(2026, 11, day, 8, 10, tzinfo=UTC), index != 1, eligible=True)
        for index, day in enumerate((4, 11, 18, 25))
    ]
    result = estimate_history(
        rows,
        "lot",
        arrival,
        issue,
        config=V1Config(min_history_samples=4, min_history_days=3),
    )
    assert result.probability is None
    assert result.sample_count == 4
    assert result.distinct_observation_days == 4
    assert result.fallback_level == 1
    assert result.effective_sample_size is None
    assert result.dependence_status == "unidentified_sparse_series"


def test_history_excludes_future_and_unverified_labels():
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    arrival = issue + timedelta(days=1)
    rows = [_obs("lot", issue + timedelta(days=1), True, eligible=True)] + [
        _obs("lot", issue - timedelta(days=d), True, eligible=False) for d in range(1, 5)
    ]
    result = estimate_history(rows, "lot", arrival, issue)
    assert result.sample_count == 0
    assert result.probability is None


def test_transition_uses_fetch_timestamps_and_separates_current_states():
    start = datetime(2026, 12, 1, 8, tzinfo=UTC)
    rows = []
    for day in range(4):
        when = start + timedelta(days=day)
        rows.extend(
            [
                Observation("lot", when, when, "FULL", False),
                Observation(
                    "lot",
                    when + timedelta(minutes=10),
                    when + timedelta(minutes=10),
                    "AVAILABLE",
                    True,
                ),
            ]
        )
    result = estimate_transition(
        rows,
        "lot",
        "FULL",
        10,
        start + timedelta(days=5),
        config=V1Config(min_transition_samples=3, min_transition_days=2),
    )
    assert result.probability is None
    assert result.dependence_status == "unidentified_constant_series"
    assert result.sample_count == 4
    assert result.fallback_level == 1


def test_transition_targets_the_requested_horizon_across_intermediate_samples():
    start = datetime(2026, 12, 1, 8, tzinfo=UTC)
    rows = []
    for day in range(4):
        at = start + timedelta(days=day)
        rows.extend(
            [
                Observation("lot", at, at, "FULL", False),
                Observation(
                    "lot", at + timedelta(minutes=10), at + timedelta(minutes=10), "AVAILABLE", True
                ),
                Observation(
                    "lot", at + timedelta(minutes=20), at + timedelta(minutes=20), "AVAILABLE", True
                ),
            ]
        )
    estimate = estimate_transition(
        rows,
        "lot",
        "FULL",
        20,
        start + timedelta(days=5),
        config=V1Config(min_transition_samples=3, min_transition_days=2),
    )
    assert estimate.probability is None
    assert estimate.dependence_status == "unidentified_constant_series"
    assert estimate.sample_count == 4


def test_v1_formula_keeps_missing_separate_from_zero_and_records_contributions():
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    arrival = issue + timedelta(minutes=30)
    history = HistoryEstimate(
        0.8, 12, 4, 12, 1.0, 1, "manifest_declared_real_gis_training_candidates", issue
    )
    transition = TransitionEstimate(
        0.2514, 20, 4, 1, "FULL", 30, effective_sample_size=10, dependence_status="estimated_ar1"
    )
    result = predict_v1(
        historical=history,
        transition=transition,
        issue_at=issue,
        arrival_at=arrival,
        current_status="FULL",
        current_source="live",
        current_observed_at=issue - timedelta(days=2),
        current_fetched_at=issue - timedelta(minutes=2),
    )
    assert result.exact_horizon_minutes == 30
    assert result.rounded_horizon_minutes == 30
    assert result.arrival_at == arrival
    assert result.current_occupancy_weight == pytest.approx(0.30)
    assert result.historical_weight == pytest.approx(0.70)
    assert result.base_probability == pytest.approx(0.63542)


def test_context_is_preserved_as_metadata_without_changing_v1_probability():
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    history = HistoryEstimate(
        0.8, 12, 4, 12, 1.0, 1, "manifest_declared_real_gis_training_candidates", issue
    )
    transition = TransitionEstimate(0.2514, 20, 4, 1, "FULL", 30)
    inputs = {
        "historical": history,
        "transition": transition,
        "issue_at": issue,
        "arrival_at": issue + timedelta(minutes=30),
        "current_status": "FULL",
        "current_source": "live",
        "current_observed_at": issue - timedelta(minutes=20),
        "current_fetched_at": issue - timedelta(minutes=2),
    }
    base = predict_v1(**inputs)
    contextual = predict_v1(
        **inputs,
        context={
            "event_active": True,
            "active_event_count": 2,
            "event_source_coverage": "partial",
            "closure_active": None,
            "neighboring_available_count": None,
        },
    )
    assert contextual.base_probability == base.base_probability
    assert contextual.event_active is True
    assert contextual.active_event_count == 2
    assert contextual.event_source_coverage == "partial"
    assert contextual.closure_active is None
    assert contextual.neighboring_available_count is None


def test_json_model_artifact_round_trips_and_rejects_corrupt_evidence():
    observations = [
        _obs("lot", datetime(2026, 12, 1, 8, tzinfo=UTC), True, eligible=True),
        _obs("lot", datetime(2026, 12, 2, 8, tzinfo=UTC), False, eligible=True),
    ]
    artifact = HistoricalParkingModel.create_artifact(observations, "a" * 64)
    model = HistoricalParkingModel.from_artifact(artifact)
    assert len(model.observations) == 2
    artifact["config"]["min_history_samples"] = 0
    with pytest.raises(ValueError, match="configuration checksum"):
        HistoricalParkingModel.from_artifact(artifact)
    artifact = HistoricalParkingModel.create_artifact(observations, "a" * 64)
    artifact["observations"][0]["available"] = "yes"
    with pytest.raises(ValueError, match="observation"):
        HistoricalParkingModel.from_artifact(artifact)


def _obs(lot, at, available, *, eligible):
    return Observation(
        lot_id=lot,
        observed_at=at,
        fetched_at=at,
        status="AVAILABLE" if available else "FULL",
        available=available,
        training_eligible=eligible,
    )
