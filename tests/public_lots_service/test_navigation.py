import uuid
from datetime import UTC, datetime

import httpx
import pytest
from botocore.exceptions import ClientError, NoCredentialsError, ReadTimeoutError
from pydantic import ValidationError

from services.public_lots_service.main import app
from services.public_lots_service.routes.navigation import RouteRequest
from services.public_lots_service.services.navigation_provider import (
    driving_seconds,
    walking_seconds,
)
from services.public_lots_service.services.routing_policy import (
    _ApiKeyRoutesClient,
    _read_api_key,
    invalidate_api_key_cache,
    routing_policy,
)
from services.shared.auth import get_current_user
from services.shared.config import settings
from services.shared.errors import AppError
from services.shared.models import User


class RoutesClient:
    def __init__(self, response: dict | None = None, error: Exception | None = None) -> None:
        self.response = (
            response
            if response is not None
            else {
                "Routes": [
                    {
                        "Summary": {"Duration": 1860},
                        "Legs": [{"Geometry": {"LineString": [[34.8, 32.1], [34.81, 32.1]]}}],
                    }
                ]
            }
        )
        self.request: dict | None = None
        self.error = error

    def calculate_routes(self, **kwargs: object) -> dict:
        self.request = kwargs
        if self.error:
            raise self.error
        return self.response


def test_aws_route_uses_selected_departure_and_traffic() -> None:
    client = RoutesClient()
    departure = datetime(2026, 12, 2, 16, 0, tzinfo=UTC)
    duration = driving_seconds(client, (31.9, 34.8), (32.1, 34.8), departure)
    assert client.request == {
        "Origin": [34.8, 31.9],
        "Destination": [34.8, 32.1],
        "DepartureTime": "2026-12-02T16:00:00Z",
        "LegAdditionalFeatures": ["Summary"],
        "TravelMode": "Car",
        "Traffic": {"Usage": "UseTrafficData"},
    }
    assert duration == 1860


def test_aws_route_depart_now_uses_traffic_without_departure_time() -> None:
    client = RoutesClient()

    assert driving_seconds(client, (31.9, 34.8), (32.1, 34.8), None) == 1860
    assert client.request is not None
    assert client.request["DepartNow"] is True
    assert client.request["Traffic"] == {"Usage": "UseTrafficData"}
    assert "DepartureTime" not in client.request


def test_empty_routes_are_unavailable() -> None:
    with pytest.raises(AppError) as error:
        driving_seconds(RoutesClient({"Routes": []}), (31.9, 34.8), (32.1, 34.8), datetime.now(UTC))
    assert error.value.status == 502


def test_missing_route_summary_is_unavailable() -> None:
    with pytest.raises(AppError) as error:
        driving_seconds(
            RoutesClient({"Routes": [{}]}),
            (31.9, 34.8),
            (32.1, 34.8),
            datetime(2026, 12, 2, 16, 0, tzinfo=UTC),
        )
    assert error.value.code == "ROUTES_UNAVAILABLE"


@pytest.mark.parametrize("invalid_duration", [0, -1, 86401, 0.1, float("nan"), True])
def test_invalid_route_duration_is_rejected(invalid_duration: int | float | bool) -> None:
    with pytest.raises(AppError) as error:
        driving_seconds(
            RoutesClient({"Routes": [{"Summary": {"Duration": invalid_duration}}]}),
            (31.9, 34.8),
            (32.1, 34.8),
            datetime(2026, 12, 2, 16, 0, tzinfo=UTC),
        )
    assert error.value.code == "ROUTES_UNAVAILABLE"


def test_route_rejects_identical_origin_and_destination() -> None:
    with pytest.raises(ValidationError):
        RouteRequest.model_validate(
            {
                "origin": {"lat": 32.08, "lon": 34.78},
                "destination": {"lat": 32.08, "lon": 34.78},
            }
        )


@pytest.mark.parametrize(
    "coordinate",
    [
        {"lat": 91, "lon": 34.8},
        {"lat": 32.1, "lon": 181},
        {"lat": float("nan"), "lon": 34.8},
        {"lat": 32.1, "lon": float("inf")},
    ],
)
def test_route_rejects_out_of_range_or_non_finite_coordinates(coordinate: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        RouteRequest.model_validate(
            {
                "origin": coordinate,
                "destination": {"lat": 32.2, "lon": 34.9},
            }
        )


def test_walking_route_requests_summary() -> None:
    client = RoutesClient()

    duration, distance_m, geometry = walking_seconds(client, (32.1, 34.8), (32.2, 34.9))

    assert client.request == {
        "Origin": [34.8, 32.1],
        "Destination": [34.9, 32.2],
        "TravelMode": "Pedestrian",
        "LegGeometryFormat": "Simple",
        "LegAdditionalFeatures": ["Summary"],
    }
    assert duration == 1860
    assert distance_m == pytest.approx(942.0, rel=0.01)
    assert geometry == [(32.1, 34.8), (32.1, 34.81)]


@pytest.mark.parametrize(
    ("provider_error", "expected_code", "diagnostic_code"),
    [
        (NoCredentialsError(), "ROUTES_UNAVAILABLE", "AWS_CREDENTIALS_MISSING"),
        (
            ClientError(
                {"Error": {"Code": "ExpiredToken", "Message": "expired"}},
                "CalculateRoutes",
            ),
            "ROUTES_UNAVAILABLE",
            "AWS_CREDENTIALS_EXPIRED",
        ),
        (
            ClientError(
                {"Error": {"Code": "AccessDeniedException", "Message": "denied"}},
                "CalculateRoutes",
            ),
            "ROUTES_UNAVAILABLE",
            "AWS_ACCESS_DENIED",
        ),
        (
            ReadTimeoutError(endpoint_url="https://geo-routes.us-east-1.amazonaws.com"),
            "ROUTES_TIMEOUT",
            "AWS_PROVIDER_TIMEOUT",
        ),
    ],
)
def test_route_provider_errors_return_sanitized_dev_diagnostics(
    monkeypatch: pytest.MonkeyPatch,
    provider_error: Exception,
    expected_code: str,
    diagnostic_code: str,
) -> None:
    monkeypatch.setattr(settings, "ENV", "dev")
    with pytest.raises(AppError) as error:
        driving_seconds(
            RoutesClient(error=provider_error),
            (31.9, 34.8),
            (32.1, 34.8),
            datetime(2026, 12, 2, 16, 0, tzinfo=UTC),
        )

    assert error.value.code == expected_code
    assert error.value.details is not None
    assert error.value.details["diagnostic_code"] == diagnostic_code
    assert len(error.value.details["correlation_id"]) == 32
    assert "expired" not in error.value.message
    assert "denied" not in error.value.message


def test_route_provider_errors_do_not_expose_diagnostics_outside_development(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    with pytest.raises(AppError) as error:
        driving_seconds(
            RoutesClient(error=NoCredentialsError()),
            (31.9, 34.8),
            (32.1, 34.8),
            datetime(2026, 12, 2, 16, 0, tzinfo=UTC),
        )

    assert error.value.details is None
    assert "credentials" not in error.value.message.lower()


@pytest.mark.asyncio
async def test_authenticated_route_endpoint_uses_aws(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = RoutesClient()
    monkeypatch.setattr(settings, "SEARCH_V2_ROUTING_ENABLED", True)
    monkeypatch.setattr(routing_policy, "_client_factory", lambda: client)
    departure = "2026-12-02T16:00:00Z"
    app.dependency_overrides[get_current_user] = lambda: User(id=uuid.uuid4())
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as authed_client:
            response = await authed_client.post(
                "/v1/navigation/driving-eta",
                json={
                    "origin": {"lat": 31.9, "lon": 34.8},
                    "destination": {"lat": 32.1, "lon": 34.8},
                    "departure_at": departure,
                },
            )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 200
    assert response.json()["arrival_at"] == "2026-12-02T16:31:00Z"
    assert response.json()["source"] == "amazon_location_routes"


@pytest.mark.asyncio
async def test_authenticated_route_endpoint_defaults_to_now(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = RoutesClient()
    monkeypatch.setattr(settings, "SEARCH_V2_ROUTING_ENABLED", True)
    monkeypatch.setattr(routing_policy, "_client_factory", lambda: client)
    app.dependency_overrides[get_current_user] = lambda: User(id=uuid.uuid4())
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as authed_client:
            response = await authed_client.post(
                "/v1/navigation/driving-eta",
                json={
                    "origin": {"lat": 31.9, "lon": 34.8},
                    "destination": {"lat": 32.1, "lon": 34.8},
                },
            )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 200
    assert client.request is not None
    assert client.request["DepartNow"] is True
    assert client.request["Traffic"] == {"Usage": "UseTrafficData"}
    assert "DepartureTime" not in client.request
    result = response.json()
    departure = datetime.fromisoformat(result["departure_at"])
    arrival = datetime.fromisoformat(result["arrival_at"])
    assert (arrival - departure).total_seconds() == 1860


@pytest.mark.asyncio
async def test_authenticated_route_endpoint_is_disabled_by_server_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "SEARCH_V2_ROUTING_ENABLED", False)
    app.dependency_overrides[get_current_user] = lambda: User(id=uuid.uuid4())
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as authed_client:
            response = await authed_client.post(
                "/v1/navigation/driving-eta",
                json={
                    "origin": {"lat": 31.9, "lon": 34.8},
                    "destination": {"lat": 32.1, "lon": 34.8},
                },
            )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ROUTES_DISABLED"


# ---------------------------------------------------------------------------
# Pedestrian duration extraction
# ---------------------------------------------------------------------------

_PEDESTRIAN_NESTED = {
    "Routes": [
        {
            "Legs": [
                {
                    "PedestrianLegDetails": {"Summary": {"Overview": {"Duration": 420}}},
                    "Geometry": {"LineString": [[34.8, 32.1], [34.805, 32.1]]},
                }
            ]
        }
    ]
}

_PEDESTRIAN_TOP_LEVEL = {
    "Routes": [
        {
            "Summary": {"Duration": 300},
            "Legs": [{"Geometry": {"LineString": [[34.8, 32.1], [34.802, 32.1]]}}],
        }
    ]
}


def test_walking_extracts_nested_pedestrian_duration() -> None:
    client = RoutesClient(_PEDESTRIAN_NESTED)
    duration, distance, geometry = walking_seconds(client, (32.1, 34.8), (32.2, 34.9))
    assert duration == 420
    assert distance == pytest.approx(471.0, rel=0.01)
    assert geometry == [(32.1, 34.8), (32.1, 34.805)]


def test_walking_prefers_top_level_summary_when_present() -> None:
    client = RoutesClient(_PEDESTRIAN_TOP_LEVEL)
    duration, distance, geometry = walking_seconds(client, (32.1, 34.8), (32.2, 34.9))
    assert duration == 300
    assert distance == pytest.approx(188.0, rel=0.02)
    assert geometry == [(32.1, 34.8), (32.1, 34.802)]


def test_walking_rejects_zero_nested_duration() -> None:
    bad = {
        "Routes": [{"Legs": [{"PedestrianLegDetails": {"Summary": {"Overview": {"Duration": 0}}}}]}]
    }
    with pytest.raises(AppError) as error:
        walking_seconds(RoutesClient(bad), (32.1, 34.8), (32.2, 34.9))
    assert error.value.code == "ROUTES_UNAVAILABLE"


@pytest.mark.parametrize("duration", [420.5, True, 0, 7201])
@pytest.mark.parametrize("summary_shape", ["nested", "top_level"])
def test_walking_rejects_invalid_duration_values(
    duration: int | float | bool, summary_shape: str
) -> None:
    response: dict[str, object]
    if summary_shape == "nested":
        response = {
            "Routes": [
                {
                    "Legs": [
                        {
                            "PedestrianLegDetails": {
                                "Summary": {"Overview": {"Duration": duration}},
                                "Geometry": {"LineString": [[34.8, 32.1], [34.81, 32.1]]},
                            }
                        }
                    ]
                }
            ]
        }
    else:
        response = {
            "Routes": [
                {
                    "Summary": {"Duration": duration},
                    "Legs": [{"Geometry": {"LineString": [[34.8, 32.1], [34.81, 32.1]]}}],
                }
            ]
        }
    with pytest.raises(AppError) as error:
        walking_seconds(RoutesClient(response), (32.1, 34.8), (32.2, 34.9))
    assert error.value.code == "ROUTES_UNAVAILABLE"


# ---------------------------------------------------------------------------
# API key client wrapper
# ---------------------------------------------------------------------------


def test_api_key_client_injects_key_parameter() -> None:
    inner = RoutesClient()
    wrapper = _ApiKeyRoutesClient(inner, lambda: "test-key-123")
    wrapper.calculate_routes(Origin=[34.8, 32.1], Destination=[34.9, 32.2], TravelMode="Car")
    assert inner.request is not None
    assert inner.request["Key"] == "test-key-123"
    assert inner.request["TravelMode"] == "Car"


def test_api_key_client_fails_closed_when_configured_key_is_unavailable() -> None:
    inner = RoutesClient()
    wrapper = _ApiKeyRoutesClient(inner, lambda: None)
    with pytest.raises(NoCredentialsError):
        wrapper.calculate_routes(TravelMode="Car")
    assert inner.request is None


def test_api_key_client_uses_rotated_key_without_rebuilding(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    invalidate_api_key_cache()
    key_file = tmp_path / "key"
    key_file.write_text("first-key")
    monkeypatch.setattr(settings, "AWS_LOCATION_API_KEY_FILE", str(key_file))
    inner = RoutesClient()
    wrapper = _ApiKeyRoutesClient(inner, _read_api_key)

    wrapper.calculate_routes(TravelMode="Car")
    assert inner.request is not None
    assert inner.request["Key"] == "first-key"

    key_file.write_text("rotated-key")
    wrapper.calculate_routes(TravelMode="Car")
    assert inner.request is not None
    assert inner.request["Key"] == "rotated-key"


def test_read_api_key_returns_none_when_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    invalidate_api_key_cache()
    monkeypatch.setattr(settings, "AWS_LOCATION_API_KEY_FILE", "")
    assert _read_api_key() is None


def test_read_api_key_returns_none_for_missing_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    invalidate_api_key_cache()
    monkeypatch.setattr(settings, "AWS_LOCATION_API_KEY_FILE", str(tmp_path / "nonexistent"))
    assert _read_api_key() is None


def test_read_api_key_loads_from_file(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    invalidate_api_key_cache()
    key_file = tmp_path / "key"
    key_file.write_text("  my-secret-key  \n")
    monkeypatch.setattr(settings, "AWS_LOCATION_API_KEY_FILE", str(key_file))
    assert _read_api_key() == "my-secret-key"


def test_read_api_key_detects_file_rotation(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    invalidate_api_key_cache()
    key_file = tmp_path / "key"
    key_file.write_text("cached-key")
    monkeypatch.setattr(settings, "AWS_LOCATION_API_KEY_FILE", str(key_file))
    assert _read_api_key() == "cached-key"
    key_file.write_text("updated-key")
    assert _read_api_key() == "updated-key"
