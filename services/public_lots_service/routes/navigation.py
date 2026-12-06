"""Authenticated route estimate endpoint."""

from datetime import UTC, datetime
from typing import Annotated

import boto3
from botocore.config import Config
from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, Field

from services.public_lots_service.services.navigation_provider import driving_eta, walking_eta
from services.shared.auth import get_current_user
from services.shared.config import settings
from services.shared.models import User

router = APIRouter(prefix="/v1/navigation", tags=["navigation"])


class Coordinate(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class RouteRequest(BaseModel):
    origin: Coordinate
    destination: Coordinate
    departure_at: AwareDatetime | None = None


class RouteEstimate(BaseModel):
    departure_at: datetime
    arrival_at: datetime
    duration_seconds: int
    source: str = "amazon_location_routes"


@router.post("/driving-eta")
async def estimate_route(
    request: RouteRequest, _user: Annotated[User, Depends(get_current_user)]
) -> RouteEstimate:
    departure = request.departure_at or datetime.now(UTC)
    client = boto3.client(
        "geo-routes",
        region_name=settings.AWS_REGION,
        config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 1}),
    )
    seconds, arrival = await driving_eta(
        client,
        (request.origin.lat, request.origin.lon),
        (request.destination.lat, request.destination.lon),
        departure,
    )
    return RouteEstimate(
        departure_at=departure.astimezone(UTC), arrival_at=arrival, duration_seconds=seconds
    )


@router.post("/walking-eta")
async def estimate_walking_route(
    request: RouteRequest, _user: Annotated[User, Depends(get_current_user)]
) -> RouteEstimate:
    departure = request.departure_at or datetime.now(UTC)
    client = boto3.client(
        "geo-routes",
        region_name=settings.AWS_REGION,
        config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 1}),
    )
    seconds, arrival = await walking_eta(
        client,
        (request.origin.lat, request.origin.lon),
        (request.destination.lat, request.destination.lon),
        departure,
    )
    return RouteEstimate(
        departure_at=departure.astimezone(UTC),
        arrival_at=arrival,
        duration_seconds=seconds,
        source="amazon_location_routes_pedestrian",
    )
