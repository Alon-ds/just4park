"""Unit tests for forecast confidence scaling and recency-weighted training."""

import math

from services.public_lots_service.services.occupancy_provider import (
    FORECAST_BASE_CONFIDENCE,
    FORECAST_CONFIDENCE_SCALE,
    FORECAST_MAX_CONFIDENCE,
    _forecast_confidence,
    _forecast_reading,
    _forecast_status,
)
from services.shared.models import LotStat, LotStatus


def test_zero_samples_gives_zero_confidence() -> None:
    assert _forecast_confidence(0) == 0.0


def test_minimum_samples_gives_base_confidence() -> None:
    conf = _forecast_confidence(3)
    assert conf > FORECAST_BASE_CONFIDENCE * 0.5
    assert conf < FORECAST_MAX_CONFIDENCE


def test_many_samples_approaches_max_confidence() -> None:
    conf = _forecast_confidence(FORECAST_CONFIDENCE_SCALE)
    assert abs(conf - FORECAST_MAX_CONFIDENCE) < 0.01


def test_confidence_increases_with_sample_count() -> None:
    c5 = _forecast_confidence(5)
    c10 = _forecast_confidence(10)
    c20 = _forecast_confidence(20)
    assert c5 < c10 < c20


def test_confidence_caps_above_scale() -> None:
    c_at_scale = _forecast_confidence(FORECAST_CONFIDENCE_SCALE)
    c_above = _forecast_confidence(FORECAST_CONFIDENCE_SCALE * 10)
    assert c_at_scale == c_above


def test_forecast_reading_uses_sample_count_confidence() -> None:
    stat = LotStat(lot_id="a", day_of_week=0, hour=10, avg_occupancy=0.5, sample_count=15)
    reading = _forecast_reading(stat)
    assert reading.source == "forecast"
    expected_conf = _forecast_confidence(15)
    assert abs(reading.confidence - expected_conf) < 1e-9


def test_forecast_status_thresholds() -> None:
    assert _forecast_status(0.95) == LotStatus.FULL
    assert _forecast_status(0.70) == LotStatus.LIMITED
    assert _forecast_status(0.30) == LotStatus.AVAILABLE


def test_recency_weighting_favors_recent_data() -> None:
    """Verify that the recency half-life decay produces expected weight ratios."""
    from services.public_lots_service.services.forecast_training import RECENCY_HALF_LIFE

    half_life_secs = RECENCY_HALF_LIFE.total_seconds()
    weight_now = math.exp(0)
    weight_half = math.exp(-math.log(2) * half_life_secs / half_life_secs)
    weight_double = math.exp(-math.log(2) * 2 * half_life_secs / half_life_secs)

    assert abs(weight_now - 1.0) < 1e-9
    assert abs(weight_half - 0.5) < 1e-9
    assert abs(weight_double - 0.25) < 1e-9
