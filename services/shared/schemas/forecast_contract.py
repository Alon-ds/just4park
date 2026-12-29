from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class ForecastReliability(StrEnum):
    """How much a forecast can be trusted: high, medium, low, or insufficient data."""

    high = "high"
    medium = "medium"
    low = "low"
    insufficient_data = "insufficient_data"


class PredictedStatus(StrEnum):
    """The forecast status of a lot: AVAILABLE, LIMITED, FULL or UNKNOWN."""

    AVAILABLE = "AVAILABLE"
    LIMITED = "LIMITED"
    FULL = "FULL"
    UNKNOWN = "UNKNOWN"


class ForecastRequestSchema(BaseModel):
    """Request for a forecast: the lot and the planned arrival time."""

    lot_id: str
    arrival_at: datetime


class ForecastResultSchema(BaseModel):
    """A forecast: the predicted status, the probability and its interval, the reliability and the
    evidence behind it.
    """

    lot_id: str
    arrival_at: datetime
    issued_at: datetime
    predicted_status: PredictedStatus
    availability_probability: float | None = None
    prediction_interval: tuple[float, float] | None = None
    reliability: ForecastReliability
    model_version: str
    evidence_volume: int
    contributing_factors: list[str]
