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
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)


class RouteRequest(BaseModel):
    origin: Coordinate
    destination: Coordinate
    departure_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def reject_identical_points(self) -> "RouteRequest":
        if self.origin == self.destination:
            raise ValueError("origin and destination must differ")
        return self


class RouteEstimate(BaseModel):
    departure_at: datetime
    arrival_at: datetime
    duration_seconds: int
    source: str = "amazon_location_routes"


@router.post("/driving-eta")
async def estimate_route(
    request: RouteRequest, user: Annotated[User, Depends(get_current_user)]
) -> RouteEstimate:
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
