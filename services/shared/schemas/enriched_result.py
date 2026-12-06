"""Enriched parking search result with walking ETA and price estimate."""

from datetime import datetime

from pydantic import BaseModel

from services.shared.schemas.public_lot import LotOut


class WalkingEstimate(BaseModel):
    duration_seconds: int
    walking_departure_at: datetime | None = None
    arrival_at: datetime
    walking_distance_m: int | None = None
    route_source: str = "amazon_location_routes"
    status: str = "ok"


class PriceEstimate(BaseModel):
    total_agorot: int | None = None
    status: str
    tariff_source: str | None = None
    reason: str | None = None


class AvailabilityForecast(BaseModel):
    predicted_status: str
    availability_probability: float | None = None
    data_confidence: float | None = None
    reliability: str
    source: str


class EnrichedLot(BaseModel):
    lot: LotOut
    walking: WalkingEstimate | None = None
    price: PriceEstimate | None = None
    forecast: AvailabilityForecast | None = None


class EnrichedSearchResult(BaseModel):
    results: list[EnrichedLot]
    partial_errors: list[str] | None = None
