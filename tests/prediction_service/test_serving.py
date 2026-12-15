from datetime import UTC, datetime, timedelta

import pytest

from services.prediction_service.serving import PredictionRequest, predict_availability_batch
from services.shared.config import settings


def test_disabled_mode_returns_no_probability(monkeypatch) -> None:
    monkeypatch.setattr(settings, "PREDICTION_MODE", "disabled")
    monkeypatch.setattr(settings, "PREDICTION_RELEASE_GATE_PASSED", False)
    request = PredictionRequest(
        "fixture-candidate-b",
        datetime(2026, 12, 6, 12, tzinfo=UTC),
        datetime(2026, 12, 6, 13, tzinfo=UTC),
    )

    result = predict_availability_batch([request])[request.lot_id]

    assert result.status == "disabled"
    assert result.probability_available is None
    assert result.horizon_minutes == 60
    assert result.model_version is None


def test_experimental_v1_preview_abstains_when_temporal_dependence_is_unidentified(
    monkeypatch,
) -> None:
    from services.prediction_service.v1 import HistoricalParkingModel, Observation

    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "experimental_preview")
    monkeypatch.setattr(settings, "PREDICTION_V1_PREVIEW_ENABLED", True)
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    observations = tuple(
        Observation(
            "lot",
            datetime(2026, 11, day, 8, 10, tzinfo=UTC),
            datetime(2026, 11, day, 8, 10, tzinfo=UTC),
            "AVAILABLE",
            True,
        )
        for day in (28, 4, 11, 18, 25)
    )
    model = HistoricalParkingModel(observations, "a" * 64, "1.0.0")
    request = PredictionRequest(
        "lot",
        issue,
        issue + timedelta(minutes=27),
        current_status="FULL",
        current_source="live",
        current_observed_at=issue - timedelta(days=1),
        current_fetched_at=issue - timedelta(minutes=2),
    )
    result = predict_availability_batch([request], experimental_v1_model=model)["lot"]
    assert result.status == "experimental_unavailable"
    assert result.model_horizon_minutes == 30
    assert result.target_arrival_time == issue + timedelta(minutes=27)
    assert result.probability_available is None
    assert "dependence" in (result.unavailable_reason or "")
    assert result.validated_for_production is False


def test_experimental_v1_fails_closed_outside_dev(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "experimental_preview")
    monkeypatch.setattr(settings, "PREDICTION_V1_PREVIEW_ENABLED", True)
    issue = datetime(2026, 12, 9, 8, tzinfo=UTC)
    result = predict_availability_batch(
        [PredictionRequest("lot", issue, issue + timedelta(minutes=30))]
    )["lot"]
    assert result.status == "disabled"
    assert result.probability_available is None


def test_synthetic_demo_is_labeled_and_never_validated(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "synthetic_demo")
    request = PredictionRequest(
        "fixture-candidate-b",
        datetime(2026, 12, 6, 12, tzinfo=UTC),
        datetime(2026, 12, 6, 12, 30, tzinfo=UTC),
    )

    result = predict_availability_batch([request])[request.lot_id]

    assert result.status == "synthetic_demo"
    assert result.probability_available == 0.88
    assert result.horizon_minutes == 30
    assert result.model_version == "fixture-v1"


def test_synthetic_demo_is_disabled_outside_development(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "synthetic_demo")
    request = PredictionRequest(
        "fixture-candidate-b", datetime.now(UTC), datetime.now(UTC) + timedelta(minutes=10)
    )

    result = predict_availability_batch([request])[request.lot_id]

    assert result.status == "disabled"
    assert result.probability_available is None


def test_candidate_specific_horizons_include_120_minute_model_window(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "synthetic_demo")
    issue = datetime(2026, 12, 6, 12, tzinfo=UTC)
    requests = [
        PredictionRequest("lot-15", issue, issue + timedelta(minutes=15)),
        PredictionRequest("lot-30", issue, issue + timedelta(minutes=30)),
        PredictionRequest("lot-60", issue, issue + timedelta(minutes=60)),
        PredictionRequest("lot-120", issue, issue + timedelta(minutes=120)),
        PredictionRequest("lot-unsupported", issue, issue + timedelta(minutes=45)),
    ]

    results = predict_availability_batch(requests)

    assert [results[request.lot_id].horizon_minutes for request in requests] == [
        15,
        30,
        60,
        120,
        45,
    ]
    assert [results[request.lot_id].model_horizon_minutes for request in requests] == [
        15,
        30,
        60,
        120,
        None,
    ]
    assert all(
        results[request.lot_id].probability_available is not None for request in requests[:4]
    )
    assert results["lot-unsupported"].probability_available is None
    assert all(results[request.lot_id].status == "synthetic_demo" for request in requests)


def test_horizon_selection_rejects_interpolation_and_accepts_subminute_route_rounding() -> None:
    from services.prediction_service.serving import _nearest_supported_horizon

    assert _nearest_supported_horizon(15.6) is None
    assert _nearest_supported_horizon(119.75) == 120


def test_synthetic_mode_withholds_probability_for_unsupported_horizon(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "synthetic_demo")
    issue = datetime(2026, 12, 6, 12, tzinfo=UTC)

    result = predict_availability_batch(
        [PredictionRequest("lot", issue, issue + timedelta(minutes=45))]
    )["lot"]

    assert result.status == "synthetic_demo"
    assert result.model_horizon_minutes is None
    assert result.probability_available is None
    assert result.unavailable_reason == "unsupported model horizon"


def test_validated_mode_rejects_unsupported_horizon_and_needs_gate(monkeypatch) -> None:
    monkeypatch.setattr(settings, "PREDICTION_MODE", "validated_real")
    monkeypatch.setattr(settings, "PREDICTION_RELEASE_GATE_PASSED", False)
    issue = datetime(2026, 12, 6, 12, tzinfo=UTC)

    result = predict_availability_batch(
        [PredictionRequest("lot", issue, issue + timedelta(minutes=45))]
    )["lot"]

    assert result.status == "unavailable"
    assert result.probability_available is None
    assert result.model_horizon_minutes is None
    assert result.unavailable_reason == "unsupported model horizon"


def test_validated_model_is_served_only_after_release_gate(monkeypatch) -> None:
    monkeypatch.setattr(settings, "PREDICTION_MODE", "validated_real")
    monkeypatch.setattr(settings, "PREDICTION_RELEASE_GATE_PASSED", False)
    issue = datetime(2026, 12, 6, 12, tzinfo=UTC)
    request = PredictionRequest("lot", issue, issue + timedelta(minutes=60))
    model = {60: ("calibrated-v1", lambda _request: 0.73)}

    blocked = predict_availability_batch([request], validated_models=model)["lot"]
    monkeypatch.setattr(settings, "PREDICTION_RELEASE_GATE_PASSED", True)
    served = predict_availability_batch([request], validated_models=model)["lot"]

    assert blocked.status == "unavailable"
    assert blocked.probability_available is None
    assert served.status == "validated_real"
    assert served.probability_available == 0.73
    assert served.model_version == "calibrated-v1"


def test_identical_model_inputs_are_inferred_once_per_batch(monkeypatch) -> None:
    monkeypatch.setattr(settings, "PREDICTION_MODE", "validated_real")
    monkeypatch.setattr(settings, "PREDICTION_RELEASE_GATE_PASSED", True)
    issue = datetime(2026, 12, 6, 12, tzinfo=UTC)
    request = PredictionRequest("lot", issue, issue + timedelta(minutes=60))
    calls = 0

    def predict(_request: PredictionRequest) -> float:
        nonlocal calls
        calls += 1
        return 0.73

    result = predict_availability_batch(
        [request, request], validated_models={60: ("calibrated-v1", predict)}
    )

    assert calls == 1
    assert result["lot"].status == "validated_real"
    assert result["lot"].probability_available == 0.73


@pytest.mark.parametrize(
    "invalid_probability", [True, None, "0.8", float("nan"), float("inf"), -0.01, 1.01]
)
def test_validated_model_rejects_non_numeric_and_non_finite_probabilities(
    monkeypatch, invalid_probability
) -> None:
    monkeypatch.setattr(settings, "PREDICTION_MODE", "validated_real")
    monkeypatch.setattr(settings, "PREDICTION_RELEASE_GATE_PASSED", True)
    issue = datetime(2026, 12, 6, 12, tzinfo=UTC)
    request = PredictionRequest("lot", issue, issue + timedelta(minutes=60))
    model = {60: ("bad-output", lambda _request: invalid_probability)}

    result = predict_availability_batch([request], validated_models=model)["lot"]

    assert result.status == "unavailable"
    assert result.probability_available is None


def test_shadow_mode_never_returns_user_facing_probability(monkeypatch) -> None:
    monkeypatch.setattr(settings, "PREDICTION_MODE", "shadow")
    issue = datetime(2026, 12, 6, 12, tzinfo=UTC)

    result = predict_availability_batch(
        [PredictionRequest("lot", issue, issue + timedelta(minutes=60))]
    )["lot"]

    assert result.status == "shadow_unavailable"
    assert result.probability_available is None


def test_shadow_persistence_baseline_does_not_emit_future_probability(monkeypatch) -> None:
    monkeypatch.setattr(settings, "PREDICTION_MODE", "shadow")
    issue = datetime(2026, 12, 6, 12, tzinfo=UTC)
    real = PredictionRequest(
        "real-lot",
        issue,
        issue + timedelta(minutes=15),
        current_status="AVAILABLE",
        current_source="live",
        current_observed_at=issue - timedelta(minutes=2),
        current_is_stale=False,
    )
    sample = PredictionRequest(
        "sample-lot",
        issue,
        issue + timedelta(minutes=15),
        current_status="AVAILABLE",
        current_source="sample",
        current_observed_at=issue - timedelta(minutes=2),
    )

    results = predict_availability_batch([real, sample])

    assert results["real-lot"].probability_available is None
    assert results["real-lot"].status == "shadow_unavailable"
    assert results["real-lot"].model_version == "persistence-baseline-v1"
    assert results["real-lot"].source == "shadow"
    assert results["sample-lot"].probability_available is None
    assert results["sample-lot"].model_version == "persistence-baseline-v1"


def test_readiness_diagnostics_are_sanitized_and_fail_closed() -> None:
    from services.prediction_service.diagnostics import readiness_by_horizon

    horizons = readiness_by_horizon({})

    assert [item["model_horizon_minutes"] for item in horizons] == [15, 30, 60, 120]
    assert all(item["ready_for_production"] is False for item in horizons)
    assert all(item["brier_score"] is None for item in horizons)


def test_per_horizon_metrics_ignore_synthetic_and_compute_proper_scores() -> None:
    from services.prediction_service.evaluation import evaluate_horizon_rows

    rows = [
        {
            "model_horizon_minutes": 15,
            "source": "validated_model",
            "probability_available": 0.8,
            "outcome_available": True,
        },
        {
            "model_horizon_minutes": 15,
            "source": "validated_model",
            "probability_available": 0.4,
            "outcome_available": False,
        },
        {
            "model_horizon_minutes": 15,
            "source": "synthetic_fixture",
            "probability_available": 0.99,
            "outcome_available": True,
        },
    ]

    results = evaluate_horizon_rows(rows)

    first = next(item for item in results if item["model_horizon_minutes"] == 15)
    assert first["sample_count"] == 2
    assert first["brier_score"] == pytest.approx(0.1)
    assert first["log_loss"] is not None
    assert first["pr_auc"] == 1.0
    assert first["false_availability_rate"] == 0.0
    thirty_minute = next(item for item in results if item["model_horizon_minutes"] == 30)
    assert thirty_minute["sample_count"] == 0
    assert thirty_minute["brier_score"] is None
