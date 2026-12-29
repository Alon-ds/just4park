from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator


class CalculationStatus(StrEnum):
    """Whether a price is exact, estimated or unavailable."""

    exact = "exact"
    estimated = "estimated"
    unavailable = "unavailable"


class TariffConfidence(StrEnum):
    """Evidence quality for a tariff, separate from the calculation result."""

    verified = "verified"
    published_estimate = "published_estimate"
    partial = "partial"
    unknown = "unknown"


class PriceLineItemSchema(BaseModel):
    """One line of a price breakdown, in agorot."""

    label: str
    amount_agorot: int  # integer minor units


class PriceQuoteRequestSchema(BaseModel):
    """Request for a price: the lot or listing, the arrival and exit times, and an optional tariff
    version.
    """

    lot_or_listing_id: str
    arrival_at: AwareDatetime
    exit_at: AwareDatetime
    tariff_version: int | None = Field(default=None, gt=0, strict=True)

    @field_validator("exit_at")
    @classmethod
    def exit_after_arrival(cls, v: datetime, info) -> datetime:
        """Check that the exit time is after the arrival time."""
        if "arrival_at" in info.data and v.astimezone(UTC) <= info.data["arrival_at"].astimezone(
            UTC
        ):
            raise ValueError("exit_at must be after arrival_at")
        return v


class PriceQuoteSchema(BaseModel):
    """A price quote in a response: the total, the line items, the tariff source and dates, the
    applied rules, limitations, and how reliable the price is.
    """

    id: str
    lot_or_listing_id: str
    arrival_at: datetime
    exit_at: datetime
    total_agorot: int | None
    currency: Literal["ILS"] = "ILS"
    line_items: list[PriceLineItemSchema]
    tariff_source: str
    spans_midnight: bool
    spans_weekend: bool
    calculation_status: CalculationStatus
    tariff_confidence: TariffConfidence = TariffConfidence.unknown
    valid_until: datetime
    unavailable_reason: str | None = None
    duration_minutes: int | None = None
    billing_policy: Literal["hourly", "rolling_24_hours", "entry"] | None = None
    tariff_source_url: str | None = None
    tariff_effective_from: date | None = None
    tariff_effective_until: date | None = None
    tariff_verified_at: datetime | None = None
    tariff_observed_at: datetime | None = None
    applied_tariff_rules: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    calculated_at: datetime | None = None

    @model_validator(mode="after")
    def _price_requires_supported_evidence(self) -> PriceQuoteSchema:
        """Reject a quote that has a price although its tariff evidence is partial or unknown, or
        although the calculation is unavailable.
        """
        if self.tariff_confidence in {TariffConfidence.partial, TariffConfidence.unknown}:
            if self.total_agorot is not None or self.line_items:
                raise ValueError("partial or unknown tariff evidence cannot include a price")
        if self.calculation_status == CalculationStatus.unavailable:
            if self.total_agorot is not None or self.line_items:
                raise ValueError("unavailable calculations cannot include a price")
        return self
