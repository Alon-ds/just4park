import uuid
from datetime import UTC, datetime

import httpx
import pytest

from services.public_lots_service.main import app
from services.public_lots_service.services.navigation_provider import driving_seconds
from services.public_lots_service.services.routing_policy import routing_policy
from services.shared.auth import get_current_user
from services.shared.config import settings
from services.shared.errors import AppError
from services.shared.models import User


class RoutesClient:
    def __init__(self, response: dict | None = None) -> None:
        self.response = (
            response if response is not None else {"Routes": [{"Summary": {"Duration": 1860}}]}
        )
        self.request: dict | None = None

    def calculate_routes(self, **kwargs: object) -> dict:
        self.request = kwargs
        return self.response


def test_aws_route_uses_selected_departure_and_traffic() -> None:
    client = RoutesClient()
    departure = datetime(2026, 12, 2, 16, 0, tzinfo=UTC)
    duration = driving_seconds(client, (31.9, 34.8), (32.1, 34.8), departure)
    assert client.request == {
        "Origin": [34.8, 31.9],
        "Destination": [34.8, 32.1],
        "DepartureTime": "2026-12-02T16:00:00Z",
        "TravelMode": "Car",
        "Traffic": {"Usage": "UseTrafficData"},
    }
    assert duration == 1860


def test_missing_duration_is_unavailable() -> None:
    with pytest.raises(AppError) as error:
        driving_seconds(RoutesClient({"Routes": []}), (31.9, 34.8), (32.1, 34.8), datetime.now(UTC))
    assert error.value.status == 502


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
    assert response.json()["source"] == "amazon_location_routes_v2"
    assert response.json()["traffic_data_available"] is True


@pytest.mark.asyncio
async def test_authenticated_route_endpoint_is_disabled_by_server_policy() -> None:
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


@pytest.mark.asyncio
async def test_navigation_readiness_is_non_billable_and_reports_disabled(monkeypatch) -> None:
    monkeypatch.setattr(settings, "SEARCH_V2_ROUTING_ENABLED", False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/v1/navigation/readiness")
    assert response.status_code == 200
    assert response.json() == {
        "enabled": False,
        "region_configured": True,
        "sdk_client_initializable": False,
        "provider_call_made": False,
    }


@pytest.mark.asyncio
async def test_places_suggestions_use_authenticated_mock_provider(monkeypatch) -> None:
    monkeypatch.setattr(settings, "GEOCODING_PROVIDER", "mock")
    monkeypatch.setattr(settings, "AMAZON_PLACES_ENABLED", False)
    app.dependency_overrides[get_current_user] = lambda: User(id=uuid.uuid4())
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            suggestions = await client.get(
                "/v1/navigation/places/suggest", params={"q": "rishon", "language": "en"}
            )
            resolved = await client.post(
                "/v1/navigation/places/resolve",
                json={"place_id": "fixture-rishon", "language": "en"},
            )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert suggestions.status_code == 200
    assert suggestions.json()["results"][0]["lat"] == 31.973
    assert resolved.status_code == 200
    assert resolved.json()["result"]["lon"] == 34.7925
