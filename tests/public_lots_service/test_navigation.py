from datetime import UTC, datetime, timedelta

import httpx
import pytest

from services.public_lots_service.main import app
from services.public_lots_service.services.navigation_provider import driving_eta, walking_eta
from services.shared.auth import get_current_user
from services.shared.errors import AppError


class RoutesClient:
    def __init__(self, response: dict | None = None) -> None:
        self.response = (
            response if response is not None else {"Routes": [{"Summary": {"Duration": 1860}}]}
        )
        self.request: dict | None = None

    def calculate_routes(self, **kwargs: object) -> dict:
        self.request = kwargs
        return self.response


@pytest.mark.asyncio
async def test_aws_route_uses_selected_departure_and_traffic() -> None:
    client = RoutesClient()
    departure = datetime(2026, 12, 2, 16, 0, tzinfo=UTC)
    duration, arrival = await driving_eta(client, (31.9, 34.8), (32.1, 34.8), departure)
    assert client.request == {
        "Origin": [34.8, 31.9],
        "Destination": [34.8, 32.1],
        "DepartureTime": "2026-12-02T16:00:00Z",
        "TravelMode": "Car",
        "Traffic": {"Usage": "UseTrafficData"},
    }
    assert duration == 1860
    assert arrival == departure + timedelta(minutes=31)


@pytest.mark.asyncio
async def test_missing_duration_is_unavailable() -> None:
    with pytest.raises(AppError) as error:
        await driving_eta(
            RoutesClient({"Routes": []}), (31.9, 34.8), (32.1, 34.8), datetime.now(UTC)
        )
    assert error.value.status == 502


@pytest.mark.asyncio
async def test_authenticated_route_endpoint_uses_aws(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = RoutesClient()
    monkeypatch.setattr(
        "services.public_lots_service.routes.navigation.get_routes_client",
        lambda: client,
    )
    monkeypatch.setattr(
        "services.public_lots_service.routes.navigation.check_budget",
        lambda: None,
    )
    departure = "2026-12-02T16:00:00Z"
    app.dependency_overrides[get_current_user] = lambda: object()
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
async def test_walking_eta_uses_pedestrian_mode() -> None:
    client = RoutesClient({"Routes": [{"Summary": {"Duration": 720}}]})
    departure = datetime(2026, 12, 2, 16, 0, tzinfo=UTC)
    duration, arrival = await walking_eta(client, (32.08, 34.78), (32.09, 34.78), departure)
    assert client.request["TravelMode"] == "Pedestrian"
    assert "Traffic" not in client.request
    assert duration == 720
    assert arrival == departure + timedelta(seconds=720)


@pytest.mark.asyncio
async def test_walking_eta_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    client = RoutesClient({"Routes": [{"Summary": {"Duration": 600}}]})
    monkeypatch.setattr(
        "services.public_lots_service.routes.navigation.get_routes_client",
        lambda: client,
    )
    monkeypatch.setattr(
        "services.public_lots_service.routes.navigation.check_budget",
        lambda: None,
    )
    app.dependency_overrides[get_current_user] = lambda: object()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as authed_client:
            response = await authed_client.post(
                "/v1/navigation/walking-eta",
                json={
                    "origin": {"lat": 32.08, "lon": 34.78},
                    "destination": {"lat": 32.09, "lon": 34.78},
                },
            )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 200
    assert response.json()["duration_seconds"] == 600
    assert response.json()["source"] == "amazon_location_routes_pedestrian"
