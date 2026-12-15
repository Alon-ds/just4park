from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from services.shared.models.user import DEFAULT_CITY
from services.shared.schemas.search_v2 import (
    CoordV2,
    PriceEstimateSchema,
    PriceStatus,
    SearchRequestV2,
)


def test_default_city_uses_canonical_database_identifier() -> None:
    request = SearchRequestV2(destination=CoordV2(lat=32.08, lon=34.78))

    assert request.city == DEFAULT_CITY
    assert request.max_walking_distance_m is None


@pytest.mark.parametrize("distance", [250, 500, 800, 1200, 2000, 10000])
def test_search_v2_accepts_maximum_walking_distance(distance: int) -> None:
    request = SearchRequestV2(
        destination=CoordV2(lat=32.08, lon=34.78),
        max_walking_distance_m=distance,
    )
    assert request.max_walking_distance_m == distance


@pytest.mark.parametrize("distance", [0, -1, 10001])
def test_search_v2_rejects_invalid_maximum_walking_distance(distance: int) -> None:
    with pytest.raises(ValidationError):
        SearchRequestV2(
            destination=CoordV2(lat=32.08, lon=34.78),
            max_walking_distance_m=distance,
        )


def test_coordinates_must_be_finite() -> None:
    with pytest.raises(ValidationError):
        CoordV2(lat=float("nan"), lon=34.78)


def test_time_fields_require_timezone_aware_values() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        SearchRequestV2(
            destination=CoordV2(lat=32.08, lon=34.78),
            arrival_at=datetime(2026, 12, 2, 10, 0),
        )


def test_exit_must_follow_arrival_and_duration_must_match() -> None:
    arrival = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    with pytest.raises(ValidationError, match="exit_at must be after arrival_at"):
        SearchRequestV2(
            destination=CoordV2(lat=32.08, lon=34.78),
            arrival_at=arrival,
            exit_at=arrival,
        )
    with pytest.raises(ValidationError, match="duration_minutes does not match"):
        SearchRequestV2(
            destination=CoordV2(lat=32.08, lon=34.78),
            arrival_at=arrival,
            exit_at=arrival + timedelta(hours=2),
            duration_minutes=60,
        )


def test_arrival_cannot_precede_departure() -> None:
    departure = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    with pytest.raises(ValidationError, match="arrival_at must not precede departure_at"):
        SearchRequestV2(
            destination=CoordV2(lat=32.08, lon=34.78),
            departure_at=departure,
            arrival_at=departure - timedelta(minutes=1),
        )


def test_unknown_tariff_confidence_cannot_carry_a_price() -> None:
    with pytest.raises(ValidationError, match="cannot include a price"):
        PriceEstimateSchema(
            status=PriceStatus.exact,
            total_agorot=500,
        )


def test_published_estimate_is_distinct_from_exact_verified_price() -> None:
    estimate = PriceEstimateSchema(
        status=PriceStatus.estimated,
        total_agorot=500,
        tariff_confidence="published_estimate",
    )
    assert estimate.status == PriceStatus.estimated
    assert estimate.tariff_confidence == "published_estimate"
