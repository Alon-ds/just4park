"""Amazon Location Routes v2 boundary for traffic aware driving estimates."""

import logging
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
    def calculate_routes(self, **kwargs: Any) -> dict[str, Any]: ...


def _provider_failure(exc: Exception) -> AppError:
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
    """Blocking AWS driving duration with traffic, without inventing a fallback.

    Call through ``routing_policy``, which enforces limits and runs it off the event loop.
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


def _extract_pedestrian_summary(result: dict[str, Any]) -> tuple[int, float]:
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
        distance_km = summary["Distance"]
    else:
        leg = route["Legs"][0]
        summary = leg["PedestrianLegDetails"]["Summary"]["Overview"]
        duration = summary["Duration"]
        distance_km = summary["Distance"]
    if type(duration) is not int or not 0 < duration <= 7200:
        raise ValueError("Invalid walking duration")
    if type(distance_km) not in (int, float) or not 0 < distance_km <= 100:
        raise ValueError("Invalid walking distance")
    return duration, float(distance_km) * 1000


def walking_seconds(
    client: RoutesClient,
    origin: tuple[float, float],
    destination: tuple[float, float],
) -> tuple[int, float]:
    """Blocking pedestrian duration and route distance (seconds, meters).

    Raises AppError("ROUTES_UNAVAILABLE") - never derives a duration from straight-line
    distance.
    """
    try:
        result = client.calculate_routes(
            Origin=[origin[1], origin[0]],
            Destination=[destination[1], destination[0]],
            TravelMode="Pedestrian",
            DistanceUnit="Kilometers",
            LegAdditionalFeatures=["Summary"],
        )
        seconds, distance_meters = _extract_pedestrian_summary(result)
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
    return round(seconds), distance_meters
