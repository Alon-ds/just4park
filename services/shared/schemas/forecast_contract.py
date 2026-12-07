from datetime import datetime
from enum import StrEnum
from math import isfinite

from pydantic import BaseModel, field_validator


class ForecastReliability(StrEnum):
    high = "high"
    medium = "medium"
    low = "low"
    insufficient_data = "insufficient_data"


class PredictedStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    LIMITED = "LIMITED"
    FULL = "FULL"
    UNKNOWN = "UNKNOWN"


class ServingMode(StrEnum):
    production = "production"
    shadow = "shadow"
    experimental = "experimental"
    synthetic = "synthetic"
    unavailable = "unavailable"


class ForecastRequestSchema(BaseModel):
    lot_id: str
    arrival_at: datetime


class ForecastResultSchema(BaseModel):
    lot_id: str
    arrival_at: datetime
    issued_at: datetime
    predicted_status: PredictedStatus
    availability_probability: float | None = None
    prediction_interval: tuple[float, float] | None = None
    confidence: float | None = None
    reliability: ForecastReliability
    model_version: str
    evidence_volume: int
    effective_sample_size: int | None = None
    contributing_factors: list[str]
    limitations: list[str] = []
    serving_mode: ServingMode = ServingMode.unavailable

    @field_validator("availability_probability")
    @classmethod
    def validate_probability(cls, v: float | None) -> float | None:
        if v is None:
            return None
        if not isinstance(v, int | float) or not isfinite(v):
            raise ValueError("availability_probability must be a finite number or null")
        if not 0.0 <= v <= 1.0:
            raise ValueError("availability_probability must be between 0 and 1 inclusive")
        return float(v)

    @field_validator("prediction_interval")
    @classmethod
    def validate_interval(cls, v: tuple[float, float] | None) -> tuple[float, float] | None:
        if v is None:
            return None
        lo, hi = v
        for x in (lo, hi):
            if not isinstance(x, int | float) or not isfinite(x):
                raise ValueError("prediction_interval bounds must be finite numbers")
            if not 0.0 <= x <= 1.0:
                raise ValueError("prediction_interval bounds must be between 0 and 1")
        if lo > hi:
            raise ValueError("prediction_interval lower bound must not exceed upper bound")
        return v

    @field_validator("issued_at", "arrival_at")
    @classmethod
    def require_timezone(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware")
        return v
