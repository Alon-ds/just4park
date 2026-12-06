"""Authenticated route estimate endpoint."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field

from services.public_lots_service.routes.lots import require_internal_key
from services.public_lots_service.services.geocoding_provider import (
    PlaceSuggestion,
    make_places_provider,
)
from services.public_lots_service.services.routing_policy import routing_policy
from services.shared.auth import get_current_user
from services.shared.config import settings
from services.shared.models import User

router = APIRouter(prefix="/v1/navigation", tags=["navigation"])


@router.get("/readiness")
async def navigation_readiness() -> dict[str, object]:
    """Report non-secret provider configuration without making a provider call."""
    client_ready = routing_policy.can_initialize_client()
    return {
        "enabled": settings.SEARCH_V2_ROUTING_ENABLED,
        "region_configured": bool(settings.AWS_REGION),
        "sdk_client_initializable": client_ready,
        "provider_call_made": False,
    }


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
    computed_at: datetime
    traffic_data_available: bool


class GeocodeRequest(BaseModel):
    query: str = Field(min_length=2, max_length=200)
    language: str = Field(default="he", min_length=2, max_length=5)


class PlaceResolveRequest(BaseModel):
    place_id: str = Field(min_length=1, max_length=500)
    language: str = Field(default="he", min_length=2, max_length=5)


class ReverseGeocodeRequest(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    language: str = Field(default="he", min_length=2, max_length=5)


def _place_payload(place: PlaceSuggestion) -> dict[str, object]:
    return {
        "label": place.label,
        "place_id": place.place_id,
        "lat": place.lat,
        "lon": place.lon,
    }


@router.get("/places/suggest")
async def suggest_places(
    q: str = Query(min_length=2, max_length=200),
    language: str = Query(default="he", min_length=2, max_length=5),
    _user: User = Depends(get_current_user),
) -> dict:
    provider = make_places_provider()
    places = await asyncio.to_thread(provider.suggest, q, language)
    return {
        "results": [_place_payload(place) for place in places],
        "provider": settings.GEOCODING_PROVIDER,
    }


@router.post("/places/geocode")
async def forward_geocode(request: GeocodeRequest, _user: User = Depends(get_current_user)) -> dict:
    provider = make_places_provider()
    places = await asyncio.to_thread(provider.forward_geocode, request.query, request.language)
    return {
        "results": [_place_payload(place) for place in places],
        "provider": settings.GEOCODING_PROVIDER,
    }


@router.post("/places/resolve")
async def resolve_place(
    request: PlaceResolveRequest, _user: User = Depends(get_current_user)
) -> dict:
    provider = make_places_provider()
    place = await asyncio.to_thread(provider.resolve_place, request.place_id, request.language)
    return {"result": _place_payload(place), "provider": settings.GEOCODING_PROVIDER}


@router.post("/places/reverse-geocode")
async def reverse_geocode(
    request: ReverseGeocodeRequest, _user: User = Depends(get_current_user)
) -> dict:
    provider = make_places_provider()
    place = await asyncio.to_thread(
        provider.reverse_geocode, request.lat, request.lon, request.language
    )
    return {"result": _place_payload(place), "provider": settings.GEOCODING_PROVIDER}


@router.post("/driving-eta")
async def estimate_route(
    request: RouteRequest, user: Annotated[User, Depends(get_current_user)]
) -> RouteEstimate:
    departure = (request.departure_at or datetime.now(UTC)).astimezone(UTC)
    seconds = await routing_policy.drive(
        user.id,
        (request.origin.lat, request.origin.lon),
        (request.destination.lat, request.destination.lon),
        departure,
    )
    return RouteEstimate(
        departure_at=departure,
        arrival_at=departure + timedelta(seconds=seconds),
        duration_seconds=seconds,
        source=settings.ROUTING_PROVIDER,
        computed_at=datetime.now(UTC),
        traffic_data_available=settings.ROUTING_PROVIDER == "amazon_location_routes_v2",
    )


@router.get("/usage", dependencies=[Depends(require_internal_key)])
async def provider_usage() -> dict[str, object]:
    """Provider call counters of this process only."""
    return routing_policy.usage()
