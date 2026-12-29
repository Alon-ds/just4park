"""Search V2 contract: typed request and ranked-recommendation response."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from math import isfinite
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from services.shared.models.user import DEFAULT_CITY
from services.shared.schemas.pricing_contract import TariffConfidence


class ParkingKind(StrEnum):
    """Which parking to search: public, private or both."""

    public = "public"
    private = "private"
    both = "both"


class AvailabilityTier(StrEnum):
    """The availability level of a lot: AVAILABLE, LIMITED, FULL, CLOSED or UNKNOWN."""

    available = "AVAILABLE"
    limited = "LIMITED"
    full = "FULL"
    closed = "CLOSED"
    unknown = "UNKNOWN"


class AvailabilitySource(StrEnum):
    """Where an availability reading comes from: live, forecast, sample or none."""

    live = "live"
    forecast = "forecast"
    sample = "sample"
    none = "none"


class RouteStatus(StrEnum):
    """Whether a driving or walking leg was calculated (exact) or is unavailable."""

    exact = "exact"
    unavailable = "unavailable"


class PriceStatus(StrEnum):
    """Whether a price is exact, estimated or unavailable."""

    exact = "exact"
    estimated = "estimated"
    unavailable = "unavailable"


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------


class CoordV2(BaseModel):
    """A latitude and longitude, in range and finite."""

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

    @model_validator(mode="after")
    def _finite(self) -> CoordV2:
        """Check that the coordinates are finite numbers."""
        if not isfinite(self.lat) or not isfinite(self.lon):
            raise ValueError("coordinates must be finite")
        return self


class SearchRequestV2(BaseModel):
    """The v2 search request: the destination, an optional origin, the times, the radius, the
    parking kind and the limits (budget, walking distance).
    """

    # Required
    destination: CoordV2

    # Optional origin — if absent, search is distance-only (no routing)
    origin: CoordV2 | None = None

    # Time window
    departure_at: datetime | None = None
    arrival_at: datetime | None = None
    exit_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)  # max 24h

    # Spatial
    radius_m: int = Field(default=1000, ge=50, le=5000)
    max_walking_distance_m: int | None = Field(default=None, ge=1, le=10000)
    city: str = DEFAULT_CITY

    # Constraints
    max_total_agorot: int | None = Field(default=None, ge=0)
    include_unknown_price_alternatives: bool = False
    parking_kind: ParkingKind = ParkingKind.both

    # Provider flags
    routing_enabled: bool = True  # set False to skip Amazon Location calls

    @model_validator(mode="after")
    def _validate_time_window(self) -> SearchRequestV2:
        """The stay ends either at a fixed ``exit_at`` or ``duration_minutes`` after arrival.

        Both may be sent only with ``arrival_at``, where they can be checked for agreement.
        """
        if self.duration_minutes is not None and self.exit_at and not self.arrival_at:
            raise ValueError("send either exit_at or duration_minutes when arrival_at is absent")
        times = {
            "departure_at": self.departure_at,
            "arrival_at": self.arrival_at,
            "exit_at": self.exit_at,
        }
        for name, value in times.items():
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(f"{name} must be timezone-aware")
        if self.departure_at and self.arrival_at and self.arrival_at < self.departure_at:
            raise ValueError("arrival_at must not precede departure_at")
        if self.arrival_at and self.exit_at and self.exit_at <= self.arrival_at:
            raise ValueError("exit_at must be after arrival_at")
        if (
            self.departure_at
            and self.exit_at
            and not self.arrival_at
            and self.exit_at <= self.departure_at
        ):
            raise ValueError("exit_at must be after departure_at")
        if self.duration_minutes is not None and self.arrival_at and self.exit_at:
            actual_minutes = (self.exit_at - self.arrival_at).total_seconds() / 60
            if actual_minutes != self.duration_minutes:
                raise ValueError("duration_minutes does not match arrival_at and exit_at")
        return self


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------


class JourneyLegSchema(BaseModel):
    """Duration for one leg of the journey (driving or walking)."""

    duration_seconds: int | None = None
    status: RouteStatus
    provider: str | None = None
    distance_meters: float | None = Field(default=None, ge=0)
    calculated_at: datetime | None = None
    geometry: list[CoordV2] | None = None


class PriceEstimateSchema(BaseModel):
    """The price of a stay in a result: the total in agorot, its status, how reliable the tariff
    is, the billed hours, whether a daily maximum applied, and the source.
    """

    total_agorot: int | None = None
    status: PriceStatus
    tariff_confidence: TariffConfidence = TariffConfidence.unknown
    billed_hours: int | None = None
    capped_by_daily_maximum: bool = False
    unavailable_reason: str | None = None
    tariff_source: str | None = None
    tariff_source_url: str | None = None
    tariff_verified_at: datetime | None = None
    tariff_observed_at: datetime | None = None
    applied_tariff_rules: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _price_requires_supported_evidence(self) -> PriceEstimateSchema:
        """Reject a price that is given although the tariff evidence is partial or unknown, or the
        calculation is unavailable.
        """
        if self.tariff_confidence in {TariffConfidence.partial, TariffConfidence.unknown}:
            if self.total_agorot is not None:
                raise ValueError("partial or unknown tariff evidence cannot include a price")
        if self.status == PriceStatus.unavailable and self.total_agorot is not None:
            raise ValueError("unavailable calculations cannot include a price")
        return self


class AvailabilityEvidenceSchema(BaseModel):
    """The evidence for a lot's availability: tier, source, when it was observed, whether it is
    stale, how fresh it is and the confidence.
    """

    tier: AvailabilityTier
    source: AvailabilitySource
    observed_at: datetime | None = None
    is_stale: bool = False
    freshness_minutes: float | None = None
    confidence: float


class ArrivalPredictionSchema(BaseModel):
    """The forecast for the arrival time: predicted status and probability (only validated ones may
    be shown as a probability), the horizon, reliability, evidence and limitations.
    """

    predicted_status: Literal["AVAILABLE", "LIMITED", "FULL", "UNKNOWN"] = "UNKNOWN"
    target_arrival_at: datetime | None = None
    issued_at: datetime | None = None
    horizon_minutes: int | None = None
    model_horizon_minutes: int | None = None
    availability_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    reliability: Literal["high", "medium", "low", "insufficient_data"] = "insufficient_data"
    serving_mode: Literal["production", "shadow", "experimental", "synthetic", "unavailable"] = (
        "unavailable"
    )
    evidence_volume: int = Field(default=0, ge=0)
    effective_sample_size: float | None = Field(default=None, ge=0.0)
    contributing_factors: list[str] = Field(default_factory=list)
    model_version: str | None = None
    source: str | None = None
    limitations: list[str] = Field(default_factory=list)
    unavailable_reason: str | None = None
    validated_for_production: bool = False
    estimate_source: Literal[
        "model",
        "current_persistence",
        "lot_history",
        "synthetic_history",
        "broad_lot_history",
        "regional_history",
        "last_known",
        "no_evidence",
    ] = "no_evidence"
    evidence_timestamp: datetime | None = None
    estimate_type: str = "none"
    research_only: bool = True


class CurrentOccupancySchema(BaseModel):
    """How full the lot is right now (or the best estimate), with its source, freshness and
    confidence.
    """

    status: AvailabilityTier
    source: AvailabilitySource
    observed_at: datetime | None = None
    freshness_minutes: float | None = None
    is_stale: bool = False
    confidence: float


class RankingExplanationSchema(BaseModel):
    """Why a lot ranked where it did: the total score, the score of each part (availability, price,
    driving, walking, distance), and the reasons, missing data and limitations.
    """

    score: float = Field(ge=0.0, le=1.0)
    # Component scores (0–1 each)
    availability_score: float
    price_score: float
    drive_score: float
    walk_score: float
    distance_score: float
    # Human-readable reasons
    reasons: list[str]
    # Fields missing from this candidate
    missing: list[str]
    # Hard or soft limitations
    limitations: list[str]


class RecommendedLotSchema(BaseModel):
    """One recommended lot: its identity and position, arrival times, driving and walking legs,
    price, current and forecast availability, and the ranking explanation. A demo lot is marked
    so the client labels it.
    """

    # Identity
    lot_id: str
    name: str
    lat: float
    lon: float
    address: str | None = None
    is_demo: bool = False  # simulated lot; clients must label it as a demo

    # Timing
    parking_arrival_at: datetime | None = None  # when the driver arrives at the lot
    destination_arrival_at: datetime | None = None  # after walking from lot to destination

    # Journey legs
    driving: JourneyLegSchema
    walking: JourneyLegSchema

    # Price
    price: PriceEstimateSchema

    # Availability
    availability: AvailabilityEvidenceSchema
    current_occupancy: CurrentOccupancySchema | None = None
    arrival_prediction: ArrivalPredictionSchema
    # Exact counts, only for counted lots whose current occupancy is known.
    capacity: int | None = None
    free_spots: int | None = None
    # Demo lot only: its occupancy counts as fresh also when a recorded loop or a constant gave it.
    counts_source: Literal["live", "recorded", "fixed"] | None = None

    # Raw
    distance_m: float

    # Explanation
    ranking: RankingExplanationSchema


class SearchResponseV2(BaseModel):
    """The v2 search response: the recommended lots, the alternatives with unknown price, the
    counts, whether routing was used, and messages about constraints and missing data.
    """

    recommendations: list[RecommendedLotSchema]  # up to 3
    unknown_price_alternatives: list[RecommendedLotSchema] = Field(default_factory=list)
    total_candidates: int
    shortlisted: int
    routing_active: bool
    generated_at: datetime
    # Set when any hard constraint removed candidates
    constraint_messages: list[str] = []
    # Set when any provider degraded
    degradation_messages: list[str] = []
