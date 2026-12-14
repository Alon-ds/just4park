"""Regression coverage for the Checkpoint 12B V1 reliability findings."""

from datetime import UTC, datetime, timedelta

import pytest

from services.prediction_service.v1 import (
    HistoryEstimate,
    Observation,
    TransitionEstimate,
    V1Config,
    estimate_history,
    estimate_transition,
    predict_v1,
)


def _empty_history() -> HistoryEstimate:
    return HistoryEstimate(None, 0, 0, None, None, 5, "research", None)


def _current_prediction(
    *,
    minutes: float,
    observed_at: datetime | None,
    fetched_at: datetime | None,
    current_is_stale: bool = False,
    transition: TransitionEstimate | None = None,
):
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    return predict_v1(
        historical=_empty_history(),
        transition=transition,
        issue_at=issue,
        arrival_at=issue + timedelta(minutes=minutes),
        current_status="AVAILABLE",
        current_source="live",
        current_observed_at=observed_at,
        current_fetched_at=fetched_at,
        current_is_stale=current_is_stale,
    )


@pytest.mark.parametrize("minutes", [0.0, 1.0, 4.99, 5.0, 5.01, 9.99])
def test_zero_is_current_only_and_positive_sub_ten_minute_horizons_abstain(minutes: float) -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = _current_prediction(
        minutes=minutes,
        observed_at=issue - timedelta(minutes=2),
        fetched_at=issue - timedelta(minutes=1),
    )

    assert result.current_status == "AVAILABLE"
    assert result.base_probability is None
    if minutes == 0:
        assert "current occupancy" in (result.unavailable_reason or "")
    else:
        assert result.unavailable_reason == "below supported ten-minute observation resolution"


@pytest.mark.parametrize("minutes", range(16))
def test_every_minute_from_zero_through_fifteen_never_converts_current_to_future(
    minutes: int,
) -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = _current_prediction(
        minutes=minutes,
        observed_at=issue - timedelta(minutes=2),
        fetched_at=issue - timedelta(minutes=1),
    )
    assert result.base_probability is None
    if minutes == 0:
        assert "current occupancy" in (result.unavailable_reason or "")
    elif minutes < 10:
        assert result.unavailable_reason == "below supported ten-minute observation resolution"
    else:
        assert (
            result.unavailable_reason == "eligible historical availability estimate is unavailable"
        )


@pytest.mark.parametrize(
    ("observed_at", "fetched_at"),
    [
        (None, timedelta(minutes=-1)),
        (timedelta(minutes=1), timedelta(minutes=-1)),
        (timedelta(minutes=-2), timedelta(minutes=1)),
        (timedelta(minutes=-1), timedelta(minutes=-2)),
    ],
)
def test_invalid_current_timestamps_never_create_current_probability(
    observed_at: timedelta | None, fetched_at: timedelta | None
) -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = _current_prediction(
        minutes=0,
        observed_at=issue + observed_at if observed_at is not None else None,
        fetched_at=issue + fetched_at if fetched_at is not None else None,
    )
    assert result.base_probability is None


def test_exact_duplicate_observation_does_not_change_count_or_probability() -> None:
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
    duplicate = estimate_history(rows + [rows[0]], "lot", arrival, issue, config=V1Config())
    assert duplicate.sample_count == original.sample_count
    assert duplicate.probability == original.probability


def test_later_fetch_correction_wins_without_counting_two_observations() -> None:
    observed = datetime(2026, 11, 4, 16, 10, tzinfo=UTC)
    first = Observation("lot", observed, observed, "FULL", False)
    corrected = Observation("lot", observed, observed + timedelta(minutes=1), "AVAILABLE", True)
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = estimate_history(
        [first, corrected],
        "lot",
        issue + timedelta(minutes=10),
        issue,
        config=V1Config(min_history_samples=1, min_history_days=1, history_time_window_minutes=120),
    )
    assert result.sample_count == 1
    assert result.probability == pytest.approx(2 / 3)
    assert result.correction_rows_collapsed == 1


def test_same_timestamp_same_fetch_conflicting_rows_are_excluded():
    observed = datetime(2026, 11, 4, 16, 10, tzinfo=UTC)
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    rows = [
        Observation("lot", observed, observed, "FULL", False),
        Observation("lot", observed, observed, "AVAILABLE", True),
    ]
    result = estimate_history(rows, "lot", issue + timedelta(minutes=10), issue)
    assert result.probability is None
    assert result.sample_count == 0


def test_sparse_varying_series_is_not_assumed_independent():
    start = datetime(2026, 11, 4, 16, 10, tzinfo=UTC)
    rows = [
        Observation("lot", start, start, "AVAILABLE", True),
        Observation("lot", start + timedelta(days=7), start + timedelta(days=7), "FULL", False),
    ]
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = estimate_history(
        rows,
        "lot",
        issue + timedelta(minutes=10),
        issue,
        config=V1Config(min_history_samples=2, min_history_days=2),
    )
    assert result.sample_count == 2
    assert result.effective_sample_size is None
    assert result.probability is None
    assert result.dependence_status == "unidentified_sparse_series"


@pytest.mark.parametrize("status,available", [("AVAILABLE", True), ("FULL", False)])
def test_constant_series_marks_dependence_unidentified_and_abstains(
    status: str, available: bool
) -> None:
    rows = []
    for week in range(4):
        start = datetime(2026, 11, 11, 16, tzinfo=UTC) + timedelta(weeks=week)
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
    assert result.sample_count == 144
    assert result.effective_sample_size is None
    assert result.dependence_status == "unidentified_constant_series"
    assert result.probability is None


def test_positive_temporal_dependence_reduces_effective_sample_size() -> None:
    rows = []
    for week in range(4):
        start = datetime(2026, 11, 11, 16, tzinfo=UTC) + timedelta(weeks=week)
        for i in range(36):
            available = i % 12 < 8
            rows.append(
                Observation(
                    "lot",
                    start + timedelta(minutes=10 * i),
                    start + timedelta(minutes=10 * i),
                    "AVAILABLE" if available else "FULL",
                    available,
                )
            )
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = estimate_history(rows, "lot", issue + timedelta(minutes=10), issue)
    assert result.effective_sample_size is not None
    assert 5 <= result.effective_sample_size < result.sample_count
    assert result.dependence_status == "estimated_ar1"


def test_stale_current_state_withholds_transition_probability() -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    transition = TransitionEstimate(
        0.8,
        20,
        4,
        1,
        "AVAILABLE",
        10,
        effective_sample_size=10.0,
        dependence_status="estimated_ar1",
    )
    result = _current_prediction(
        minutes=10,
        observed_at=issue - timedelta(minutes=2),
        fetched_at=issue - timedelta(minutes=1),
        current_is_stale=True,
        transition=transition,
    )
    assert result.current_conditional_probability is None


@pytest.mark.parametrize(
    "transition",
    [
        TransitionEstimate(
            0.8, 20, 4, 1, "FULL", 10, effective_sample_size=10.0, dependence_status="estimated_ar1"
        ),
        TransitionEstimate(
            0.8,
            20,
            4,
            1,
            "AVAILABLE",
            30,
            effective_sample_size=10.0,
            dependence_status="estimated_ar1",
        ),
        TransitionEstimate(
            1.2,
            20,
            4,
            1,
            "AVAILABLE",
            10,
            effective_sample_size=10.0,
            dependence_status="estimated_ar1",
        ),
        TransitionEstimate(0.8, 20, 4, 1, "AVAILABLE", 10),
        TransitionEstimate(
            0.8, 20, 4, 1, "AVAILABLE", 10, dependence_status="unidentified_constant_series"
        ),
    ],
)
def test_transition_with_mismatched_state_horizon_or_unidentified_ess_is_ignored(
    transition: TransitionEstimate,
) -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = _current_prediction(
        minutes=10,
        observed_at=issue - timedelta(minutes=2),
        fetched_at=issue - timedelta(minutes=1),
        transition=transition,
    )
    assert result.current_conditional_probability is None


def test_transition_estimation_rejects_future_and_malformed_observations() -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    start = issue - timedelta(days=1)
    rows = [
        Observation("lot", start, start + timedelta(minutes=1), "AVAILABLE", True),
        Observation(
            "lot", issue + timedelta(minutes=1), issue + timedelta(minutes=1), "FULL", False
        ),
    ]
    result = estimate_transition(rows, "lot", "AVAILABLE", 1, issue)
    assert result.sample_count == 0
    assert result.probability is None


def test_no_current_state_only_future_probability_for_positive_horizon() -> None:
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    transition = TransitionEstimate(
        1.0,
        20,
        4,
        1,
        "AVAILABLE",
        10,
        effective_sample_size=10.0,
        dependence_status="estimated_ar1",
    )
    result = _current_prediction(
        minutes=10,
        observed_at=issue - timedelta(minutes=2),
        fetched_at=issue - timedelta(minutes=1),
        transition=transition,
    )
    assert result.base_probability != 1.0
