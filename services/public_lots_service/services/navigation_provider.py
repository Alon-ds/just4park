"""Amazon Location Routes v2 boundary for traffic aware driving estimates."""

import logging
import math
import uuid
from datetime import UTC, datetime
from typing import Any, Protocol

from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    CredentialRetrievalError,
    NoCredentialsError,
    PartialCredentialsError,
    ReadTimeoutError,
)

from services.shared.config import settings
from services.shared.errors import AppError

logger = logging.getLogger(__name__)


class RoutesClient(Protocol):
    """The part of the AWS routes client that the code uses: `calculate_routes`."""

    def calculate_routes(self, **kwargs: Any) -> dict[str, Any]:
        """Ask the routing provider for routes (keyword arguments are passed to AWS)."""
        ...


def _provider_failure(exc: Exception) -> AppError:
    """Convert a routing provider error to an AppError with a diagnostic code (missing, expired or
    invalid credentials, access denied and so on) and a correlation id for the logs.
    """
    correlation_id = uuid.uuid4().hex
    status = 502
    code = "ROUTES_UNAVAILABLE"
    diagnostic_code = "AWS_PROVIDER_ERROR"

    if isinstance(exc, NoCredentialsError | PartialCredentialsError | CredentialRetrievalError):
        diagnostic_code = "AWS_CREDENTIALS_MISSING"
    elif isinstance(exc, ClientError):
        aws_code = exc.response.get("Error", {}).get("Code")
        if aws_code in {"ExpiredToken", "ExpiredTokenException"}:
            diagnostic_code = "AWS_CREDENTIALS_EXPIRED"
        elif aws_code == "InvalidClientTokenId":
            diagnostic_code = "AWS_CREDENTIALS_INVALID"
        elif aws_code in {"AccessDenied", "AccessDeniedException"}:
            diagnostic_code = "AWS_ACCESS_DENIED"
        elif aws_code in {
            "BadRequestException",
            "InvalidParameterException",
            "InvalidRequestException",
            "ValidationException",
        }:
            diagnostic_code = "AWS_INVALID_REQUEST"
    elif isinstance(exc, ConnectTimeoutError | ReadTimeoutError | TimeoutError):
        code = "ROUTES_TIMEOUT"
        status = 504
        diagnostic_code = "AWS_PROVIDER_TIMEOUT"
    elif isinstance(exc, ValueError | KeyError | IndexError | TypeError):
        diagnostic_code = "AWS_INVALID_RESPONSE"
    elif isinstance(exc, BotoCoreError):
        diagnostic_code = "AWS_SDK_ERROR"

    provider_request_id: str | None = None
    if isinstance(exc, ClientError):
        request_id = exc.response.get("ResponseMetadata", {}).get("RequestId")
        if isinstance(request_id, str) and request_id.isascii() and len(request_id) <= 128:
            provider_request_id = request_id

    logger.warning(
        "route_provider_failure correlation_id=%s diagnostic_code=%s provider_request_id=%s",
        correlation_id,
        diagnostic_code,
        provider_request_id or "unavailable",
    )
    details = (
        {"diagnostic_code": diagnostic_code, "correlation_id": correlation_id}
        if settings.ENV == "dev"
        else None
    )
    message = (
        "Route estimate timed out" if code == "ROUTES_TIMEOUT" else "Route estimate is unavailable"
    )
    return AppError(code, message, status, details=details)


def driving_seconds(
    client: RoutesClient,
    origin: tuple[float, float],
    destination: tuple[float, float],
    departure: datetime | None,
) -> int:
    """Ask AWS for the driving time in seconds, with traffic.

    It blocks while it waits, so call it only through the routing policy, which applies the limits
    and runs it off the main loop. It never makes up a number; if AWS fails, an error is raised.
    """
    try:
        departure_options: dict[str, str | bool] = (
            {"DepartNow": True}
            if departure is None
            else {"DepartureTime": departure.astimezone(UTC).isoformat().replace("+00:00", "Z")}
        )
        result = client.calculate_routes(
            Origin=[origin[1], origin[0]],
            Destination=[destination[1], destination[0]],
            **departure_options,
            LegAdditionalFeatures=["Summary"],
            TravelMode="Car",
            Traffic={"Usage": "UseTrafficData"},
        )
        seconds = result["Routes"][0]["Summary"]["Duration"]
        if type(seconds) is not int or not 0 < seconds <= 86400:
            raise ValueError("Invalid route duration")
    except (
        BotoCoreError,
        ClientError,
        TimeoutError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
    ) as exc:
        raise _provider_failure(exc) from exc
    return round(seconds)


def _extract_pedestrian_route(
    result: dict[str, Any],
) -> tuple[int, float | None, list[tuple[float, float]] | None]:
    """Extract duration from a pedestrian route response.

    Amazon Location Routes v2 nests the pedestrian summary differently from car
    routes:
      Car:        Routes[0].Summary.Duration
      Pedestrian: Routes[0].Legs[0].PedestrianLegDetails.Summary.Overview.Duration

    When a top-level Summary exists (future API changes), it is preferred.
    """
    route = result["Routes"][0]
    if "Summary" in route:
        summary = route["Summary"]
        duration = summary["Duration"]
    else:
        leg = route["Legs"][0]
        summary = leg["PedestrianLegDetails"]["Summary"]["Overview"]
        duration = summary["Duration"]
    if type(duration) is not int or not 0 < duration <= 7200:
        raise ValueError("Invalid walking duration")
    line = route["Legs"][0].get("Geometry", {}).get("LineString")
    geometry: list[tuple[float, float]] | None = None
    distance_meters: float | None = None
    if isinstance(line, list) and len(line) >= 2:
        geometry = []
        for position in line:
            if not isinstance(position, list) or len(position) != 2:
                raise ValueError("Invalid walking route geometry")
            longitude, latitude = position
            if (
                type(longitude) not in (int, float)
                or type(latitude) not in (int, float)
                or not math.isfinite(longitude)
                or not math.isfinite(latitude)
                or not -180 <= longitude <= 180
                or not -90 <= latitude <= 90
            ):
                raise ValueError("Invalid walking route geometry")
            geometry.append((float(latitude), float(longitude)))
        distance_meters = sum(
            _surface_distance_m(start, end)
            for start, end in zip(geometry, geometry[1:], strict=False)
        )
        if not math.isfinite(distance_meters) or distance_meters <= 0:
            raise ValueError("Invalid walking route distance")
    return duration, distance_meters, geometry


def _surface_distance_m(start: tuple[float, float], end: tuple[float, float]) -> float:
    """Great-circle segment length in meters between route-geometry coordinates."""
    lat1, lon1 = map(math.radians, start)
    lat2, lon2 = map(math.radians, end)
    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1
    half_chord = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return 6_371_008.8 * 2 * math.asin(math.sqrt(min(1.0, half_chord)))


def walking_seconds(
    client: RoutesClient,
    origin: tuple[float, float],
    destination: tuple[float, float],
) -> tuple[int, float | None, list[tuple[float, float]] | None]:
    """Ask AWS for a walking route and return (seconds, distance in metres, path points).

    It blocks while it waits. If routing is not available it raises AppError("ROUTES_UNAVAILABLE").
    It never estimates a time from the straight-line distance.
    """
    try:
        result = client.calculate_routes(
            Origin=[origin[1], origin[0]],
            Destination=[destination[1], destination[0]],
            TravelMode="Pedestrian",
            LegGeometryFormat="Simple",
            LegAdditionalFeatures=["Summary"],
        )
        seconds, distance_meters, geometry = _extract_pedestrian_route(result)
        if not 0 < seconds <= 7200:
            raise ValueError("Invalid walking duration")
    except (
        BotoCoreError,
        ClientError,
        TimeoutError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
    ) as exc:
        raise _provider_failure(exc) from exc
    return round(seconds), distance_meters, geometry
