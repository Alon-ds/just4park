from services.public_lots_service.services.occupancy_provider import (
    FORECAST_BASE_CONFIDENCE,
    FORECAST_CONFIDENCE_SCALE,
    FORECAST_MAX_CONFIDENCE,
    _forecast_confidence,
    _forecast_reading,
)
from services.shared.models import LotStat, LotStatus


def test_forecast_confidence_is_zero_for_no_samples() -> None:
    assert _forecast_confidence(0) == 0.0


def test_forecast_confidence_scales_with_sample_count() -> None:
    three = _forecast_confidence(3)
    ten = _forecast_confidence(10)
    twenty = _forecast_confidence(20)

    assert three == FORECAST_BASE_CONFIDENCE + 3 / 20 * (
        FORECAST_MAX_CONFIDENCE - FORECAST_BASE_CONFIDENCE
    )
    assert three < ten < twenty == FORECAST_MAX_CONFIDENCE


def test_forecast_confidence_caps_at_the_configured_sample_count() -> None:
    assert _forecast_confidence(FORECAST_CONFIDENCE_SCALE * 10) == FORECAST_MAX_CONFIDENCE


def test_forecast_reading_uses_confidence_as_data_quality_only() -> None:
    stat = LotStat(lot_id="test", day_of_week=0, hour=10, avg_occupancy=0.25, sample_count=10)

    reading = _forecast_reading(stat)

    assert reading.source == "forecast"
    assert reading.status == LotStatus.AVAILABLE
    assert reading.confidence == _forecast_confidence(10)
