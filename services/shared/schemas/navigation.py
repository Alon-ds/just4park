from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class RouteQuality(StrEnum):
    """How good a route estimate is: best, an estimate, or unavailable."""

    best = "best"
    estimate = "estimate"
    unavailable = "unavailable"


class NavigationEtaSchema(BaseModel):
    """A driving estimate: time with and without traffic, distance, estimated arrival, when it was
    calculated, the provider and the route quality.
    """

    duration_seconds: int
    duration_in_traffic_seconds: int | None = None
    distance_meters: int
    estimated_arrival_at: datetime
    calculated_at: datetime
    provider: str
    route_quality: RouteQuality
