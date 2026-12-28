"""Authenticated route estimate endpoint."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from services.public_lots_service.routes.lots import require_internal_key
from services.public_lots_service.services.routing_policy import routing_policy
from services.shared.auth import get_current_user
from services.shared.models import User

router = APIRouter(prefix="/v1/navigation", tags=["navigation"])


class Coordinate(BaseModel):
    """A latitude and longitude, validated to be real values in range."""

    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)


class RouteRequest(BaseModel):
    """Request for a driving estimate: origin, destination and an optional departure time. The two
    points must differ.
    """

    origin: Coordinate
    destination: Coordinate
    departure_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def reject_identical_points(self) -> "RouteRequest":
        """Reject a request whose origin and destination are the same point."""
        if self.origin == self.destination:
            raise ValueError("origin and destination must differ")
        return self


class RouteEstimate(BaseModel):
    """Driving estimate: departure time, arrival time, duration in seconds and the routing source."""

    departure_at: datetime
    arrival_at: datetime
    duration_seconds: int
    source: str = "amazon_location_routes"


@router.post("/driving-eta")
async def estimate_route(
    request: RouteRequest, user: Annotated[User, Depends(get_current_user)]
) -> RouteEstimate:
    """Estimate the driving time between two points through the routing policy (which limits and
    budgets the paid routing calls) and return the arrival time.
    """
    departure = (request.departure_at or datetime.now(UTC)).astimezone(UTC)
    seconds = await routing_policy.drive(
        user.id,
        (request.origin.lat, request.origin.lon),
        (request.destination.lat, request.destination.lon),
        request.departure_at,
    )
    return RouteEstimate(
        departure_at=departure,
        arrival_at=departure + timedelta(seconds=seconds),
        duration_seconds=seconds,
    )


@router.get("/usage", dependencies=[Depends(require_internal_key)])
async def provider_usage() -> dict[str, object]:
    """Provider call counters of this process only."""
    return routing_policy.usage()
