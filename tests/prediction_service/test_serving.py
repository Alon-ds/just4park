from datetime import UTC, datetime, timedelta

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

    assert result.prediction_status == "disabled"
    assert result.probability_available is None
    assert result.horizon_minutes == 60
    assert result.validated_for_production is False


def test_synthetic_demo_is_labeled_and_never_validated(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "synthetic_demo")
    request = PredictionRequest(
        "fixture-candidate-b",
        datetime(2026, 12, 6, 12, tzinfo=UTC),
        datetime(2026, 12, 6, 12, 39, tzinfo=UTC),
    )

    result = predict_availability_batch([request])[request.lot_id]

    assert result.prediction_status == "synthetic_demo"
    assert result.probability_available == 0.88
    assert result.horizon_minutes == 39
    assert result.validated_for_production is False


def test_synthetic_demo_is_disabled_outside_development(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "PREDICTION_MODE", "synthetic_demo")
    request = PredictionRequest(
        "fixture-candidate-b", datetime.now(UTC), datetime.now(UTC) + timedelta(minutes=10)
    )

    result = predict_availability_batch([request])[request.lot_id]

    assert result.prediction_status == "disabled"
    assert result.probability_available is None
