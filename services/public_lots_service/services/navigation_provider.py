"""Amazon Location Routes v2 boundary for traffic-aware driving and walking estimates."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from botocore.exceptions import BotoCoreError, ClientError

from services.shared.errors import AppError


class RoutesClient(Protocol):
    def calculate_routes(self, **kwargs: Any) -> dict[str, Any]: ...


async def _route_eta(
    client: RoutesClient,
    origin: tuple[float, float],
    destination: tuple[float, float],
    departure: datetime,
    travel_mode: str,
    extra_kwargs: dict[str, Any] | None = None,
) -> tuple[int, datetime]:
    departure_utc = departure.astimezone(UTC)
    kwargs: dict[str, Any] = {
        "Origin": [origin[1], origin[0]],
        "Destination": [destination[1], destination[0]],
        "DepartureTime": departure_utc.isoformat().replace("+00:00", "Z"),
        "TravelMode": travel_mode,
    }
    if extra_kwargs:
        kwargs.update(extra_kwargs)
    try:
        result = await asyncio.to_thread(client.calculate_routes, **kwargs)
        seconds = result["Routes"][0]["Summary"]["Duration"]
        if type(seconds) not in (int, float) or not 0 < seconds <= 86400:
            raise ValueError("Invalid route duration")
    except (BotoCoreError, ClientError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise AppError("ROUTES_UNAVAILABLE", "Route estimate is unavailable", 502) from exc
    duration_seconds = round(seconds)
    return duration_seconds, departure_utc + timedelta(seconds=duration_seconds)


async def driving_eta(
    client: RoutesClient,
    origin: tuple[float, float],
    destination: tuple[float, float],
    departure: datetime,
) -> tuple[int, datetime]:
    """Return AWS route duration and UTC arrival for driving with traffic."""
    return await _route_eta(
        client,
        origin,
        destination,
        departure,
        "Car",
        {"Traffic": {"Usage": "UseTrafficData"}},
    )


async def walking_eta(
    client: RoutesClient,
    origin: tuple[float, float],
    destination: tuple[float, float],
    departure: datetime,
) -> tuple[int, datetime]:
    """Return AWS route duration and UTC arrival for pedestrian walking."""
    return await _route_eta(client, origin, destination, departure, "Pedestrian")
