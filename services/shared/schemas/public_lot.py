from datetime import datetime

from pydantic import BaseModel

from services.shared.models import LotStatus


class LotOut(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    city: str
    status: LotStatus
    source: str
    freshness_minutes: float | None = None
    observed_at: datetime | None = None
    fetched_at: datetime | None = None
    is_stale: bool = False
    tariff_day: float | None = None
    tariff_night: float | None = None
    address: str | None = None
    capacity: int | None = None
    tariff_daily: float | None = None
    tariff_notes: str | None = None
    opening_hours: str | None = None
    tariff_day_text: str | None = None
    tariff_night_text: str | None = None
    tariff_daily_text: str | None = None
    confidence: float
    # Only gate-camera lots have an exact free-spot count.
    free_spots: int | None = None
    distance_m: float | None = None
    score: float | None = None
    is_demo: bool = False


class LotSearchResult(BaseModel):
    lots: list[LotOut]
    partial_error: str | None = None
