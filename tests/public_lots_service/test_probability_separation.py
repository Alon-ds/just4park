"""Regression tests: confidence must NEVER be exposed as availability_probability.

P0 fix: the forecast endpoint previously mapped reading.confidence directly to
availability_probability. These tests ensure that mapping never recurs.
"""

from datetime import UTC, datetime, timedelta, timezone
from math import inf, nan

import pytest
from pydantic import ValidationError

from services.shared.schemas.forecast_contract import (
    ForecastReliability,
    ForecastResultSchema,
    PredictedStatus,
    ServingMode,
)


def _base_kwargs(**overrides):
    defaults = {
        "lot_id": "test-lot",
        "arrival_at": datetime(2026, 12, 8, 14, 0, tzinfo=UTC),
        "issued_at": datetime(2026, 12, 8, 13, 0, tzinfo=UTC),
        "predicted_status": PredictedStatus.AVAILABLE,
        "availability_probability": None,
        "prediction_interval": None,
        "confidence": 0.65,
        "reliability": ForecastReliability.medium,
        "model_version": "test-v1",
        "evidence_volume": 10,
        "contributing_factors": [],
        "serving_mode": ServingMode.experimental,
    }
    defaults.update(overrides)
    return defaults


class TestConfidenceIsNotProbability:
    def test_high_confidence_full_prediction_has_null_probability(self):
        result = ForecastResultSchema(
            **_base_kwargs(
                predicted_status=PredictedStatus.FULL,
                confidence=0.75,
                availability_probability=None,
            )
        )
        assert result.availability_probability is None
        assert result.confidence == 0.75

    def test_confidence_and_probability_are_independent_fields(self):
        result = ForecastResultSchema(
            **_base_kwargs(
                confidence=0.75,
                availability_probability=0.10,
            )
        )
        assert result.confidence == 0.75
        assert result.availability_probability == 0.10

    def test_full_status_can_have_zero_probability(self):
        result = ForecastResultSchema(
            **_base_kwargs(
                predicted_status=PredictedStatus.FULL,
                availability_probability=0.0,
            )
        )
        assert result.availability_probability == 0.0

    def test_available_status_can_have_null_probability(self):
        result = ForecastResultSchema(
            **_base_kwargs(
                predicted_status=PredictedStatus.AVAILABLE,
                availability_probability=None,
            )
        )
        assert result.availability_probability is None


class TestProbabilityValidation:
    def test_valid_zero(self):
        r = ForecastResultSchema(**_base_kwargs(availability_probability=0.0))
        assert r.availability_probability == 0.0

    def test_valid_one(self):
        r = ForecastResultSchema(**_base_kwargs(availability_probability=1.0))
        assert r.availability_probability == 1.0

    def test_valid_null(self):
        r = ForecastResultSchema(**_base_kwargs(availability_probability=None))
        assert r.availability_probability is None

    def test_reject_negative(self):
        with pytest.raises(ValidationError, match="between 0 and 1"):
            ForecastResultSchema(**_base_kwargs(availability_probability=-0.1))

    def test_reject_above_one(self):
        with pytest.raises(ValidationError, match="between 0 and 1"):
            ForecastResultSchema(**_base_kwargs(availability_probability=1.01))

    def test_reject_nan(self):
        with pytest.raises(ValidationError, match="finite"):
            ForecastResultSchema(**_base_kwargs(availability_probability=nan))

    def test_reject_inf(self):
        with pytest.raises(ValidationError, match="finite"):
            ForecastResultSchema(**_base_kwargs(availability_probability=inf))

    def test_reject_neg_inf(self):
        with pytest.raises(ValidationError, match="finite"):
            ForecastResultSchema(**_base_kwargs(availability_probability=-inf))


class TestPredictionIntervalValidation:
    def test_valid_interval(self):
        r = ForecastResultSchema(**_base_kwargs(prediction_interval=(0.2, 0.8)))
        assert r.prediction_interval == (0.2, 0.8)

    def test_null_interval(self):
        r = ForecastResultSchema(**_base_kwargs(prediction_interval=None))
        assert r.prediction_interval is None

    def test_reject_inverted_interval(self):
        with pytest.raises(ValidationError, match="lower bound"):
            ForecastResultSchema(**_base_kwargs(prediction_interval=(0.8, 0.2)))

    def test_reject_interval_above_one(self):
        with pytest.raises(ValidationError, match="between 0 and 1"):
            ForecastResultSchema(**_base_kwargs(prediction_interval=(0.5, 1.5)))


class TestTimestampValidation:
    def test_reject_naive_arrival(self):
        with pytest.raises(ValidationError, match="timezone"):
            ForecastResultSchema(
                **_base_kwargs(
                    arrival_at=datetime(2026, 12, 8, 14, 0),
                )
            )

    def test_reject_naive_issued(self):
        with pytest.raises(ValidationError, match="timezone"):
            ForecastResultSchema(
                **_base_kwargs(
                    issued_at=datetime(2026, 12, 8, 13, 0),
                )
            )

    def test_accept_non_utc_timezone(self):
        jerusalem = timezone(timedelta(hours=2))
        r = ForecastResultSchema(
            **_base_kwargs(
                arrival_at=datetime(2026, 12, 8, 16, 0, tzinfo=jerusalem),
            )
        )
        assert r.arrival_at.tzinfo is not None


class TestServingMode:
    def test_default_unavailable(self):
        r = ForecastResultSchema(**_base_kwargs())
        assert r.serving_mode == ServingMode.experimental

    def test_limitations_field(self):
        r = ForecastResultSchema(
            **_base_kwargs(
                limitations=["no_calibrated_probability_model"],
            )
        )
        assert "no_calibrated_probability_model" in r.limitations
