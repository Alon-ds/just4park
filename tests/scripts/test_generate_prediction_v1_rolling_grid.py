from datetime import UTC, datetime, timedelta

import pytest

from scripts.generate_prediction_v1_rolling_grid import rolling_forecast_rows, summarize_grid
from services.prediction_service.v1 import HistoricalParkingModel, Observation


def _model() -> HistoricalParkingModel:
    start = datetime(2026, 11, 4, 8, tzinfo=UTC)
    rows = []
    for day in range(5):
        issue = start + timedelta(days=7 * day)
        rows.extend(
            [
                Observation("lot", issue, issue, "FULL", False),
                Observation(
                    "lot",
                    issue + timedelta(minutes=10),
                    issue + timedelta(minutes=10),
                    "FULL",
                    False,
                ),
                Observation(
                    "lot",
                    issue + timedelta(minutes=30),
                    issue + timedelta(minutes=30),
                    "FULL",
                    False,
                ),
                Observation(
                    "lot",
                    issue + timedelta(minutes=60),
                    issue + timedelta(minutes=60),
                    "FULL",
                    False,
                ),
                Observation(
                    "lot",
                    issue + timedelta(minutes=120),
                    issue + timedelta(minutes=120),
                    "FULL",
                    False,
                ),
            ]
        )
    return HistoricalParkingModel(tuple(rows), "a" * 64, "1.0.0")


def test_rolling_grid_emits_exact_ten_minute_slots_and_explicit_gate_fields():
    model = _model()
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    lot = {
        "lot_id": "lot",
        "name": "Test",
        "latitude": 32.0,
        "longitude": 34.0,
        "issue_at": issue,
        "current_status": "FULL",
        "current_source": "live",
        "current_observed_at": issue,
        "current_fetched_at": issue,
    }

    rows = rolling_forecast_rows(model, [lot], horizons=(10, 20, 30))

    assert len(rows) == 3
    assert [row["target_arrival_at"] for row in rows] == [
        (issue + timedelta(minutes=n)).isoformat() for n in (10, 20, 30)
    ]
    assert [row["rounded_horizon_minutes"] for row in rows] == [10, 20, 30]
    assert all(row["validated_for_production"] is False for row in rows)
    # Constant-outcome histories are abstained by design (dependence-adjusted ESS is unidentified),
    # so every row must carry an explicit status that agrees with its probability.
    assert all(
        (row["forecast_status"] == "issued") == (row["experimental_probability"] is not None)
        and row["forecast_status"] in {"issued", "unsupported"}
        for row in rows
    )
    assert rows[0]["configured_current_occupancy_weight"] == pytest.approx(0.45)
    # Abstained rows carry no current-occupancy contribution, so the effective weight is zero there.
    for row in rows:
        if row["experimental_probability"] is None:
            assert row["effective_current_occupancy_weight"] == 0.0
        else:
            assert row["effective_current_occupancy_weight"] == pytest.approx(0.45)


def test_rolling_grid_summary_keeps_nulls_and_groups_by_horizon_and_reason():
    summary = summarize_grid(
        [
            {
                "lot_id": "a",
                "target_arrival_at": "2026-12-11T08:00:00+00:00",
                "rounded_horizon_minutes": 10,
                "experimental_probability": 0.0,
                "fallback_level": 1,
                "unavailable_reason": None,
            },
            {
                "lot_id": "a",
                "target_arrival_at": "2026-12-11T08:10:00+00:00",
                "rounded_horizon_minutes": 20,
                "experimental_probability": None,
                "fallback_level": 5,
                "unavailable_reason": "insufficient evidence",
            },
        ]
    )

    assert summary["total_slots"] == 2
    assert summary["supported_slots"] == 1
    assert summary["unsupported_slots"] == 1
    assert summary["coverage_percentage"] == 50.0
    assert summary["coverage_by_horizon"]["10"]["supported"] == 1
    assert summary["coverage_by_horizon"]["20"]["unsupported"] == 1
    assert summary["abstention_reasons"] == {"insufficient evidence": 1}


def test_cached_grid_inference_matches_core_model_and_stale_state_is_withheld():
    model = _model()
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    lot = {
        "lot_id": "lot",
        "name": "Test",
        "latitude": 32.0,
        "longitude": 34.0,
        "issue_at": issue,
        "current_status": "FULL",
        "current_source": "live",
        "current_observed_at": issue,
        "current_fetched_at": issue,
    }
    rows = rolling_forecast_rows(model, [lot], horizons=(10, 30, 60))
    for row in rows:
        baseline = model.predict(
            lot_id="lot",
            issue_at=issue,
            arrival_at=issue + timedelta(minutes=row["exact_horizon_minutes"]),
            current_status="FULL",
            current_source="live",
            current_observed_at=issue,
            current_fetched_at=issue,
        )
        assert row["experimental_probability"] == pytest.approx(baseline.base_probability)
        assert row["historical_probability"] == pytest.approx(baseline.historical_probability)
        assert row["current_conditional_probability"] == pytest.approx(
            baseline.current_conditional_probability
        )

    stale_lot = {**lot, "current_fetched_at": issue - timedelta(minutes=11)}
    stale = rolling_forecast_rows(model, [stale_lot], horizons=(10,))[0]
    assert stale["experimental_probability"] == pytest.approx(stale["historical_probability"])
    assert stale["effective_current_occupancy_weight"] == 0.0
    assert stale["current_conditional_probability"] is None
