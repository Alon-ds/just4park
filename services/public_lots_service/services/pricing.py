"""Conservative parking price calculations from verified tariff data."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, isfinite

from services.shared.models import PublicLot


@dataclass(frozen=True)
class Tariff:
    """A tariff with explicit provenance and billing semantics."""

    hourly_agorot: int | None
    daily_max_agorot: int | None = None
    verified: bool = False
    source: str | None = None
    currency: str | None = None
    billing_unit: str | None = None
    billing_increment_minutes: int | None = None


@dataclass(frozen=True)
class PriceCalculation:
    status: str
    total_agorot: int | None
    billed_hours: int
    capped_by_daily_maximum: bool
    reason: str | None = None


def calculate_price(
    *, duration_minutes: int, tariff: Tariff, spans_midnight: bool = False
) -> PriceCalculation:
    """Calculate a conservative estimate; unknown tariffs never become free."""
    if duration_minutes <= 0:
        return PriceCalculation("unavailable", None, 0, False, "duration must be positive")
    if (
        not isinstance(tariff.hourly_agorot, int)
        or isinstance(tariff.hourly_agorot, bool)
        or tariff.hourly_agorot < 0
    ):
        return PriceCalculation("unavailable", None, 0, False, "hourly tariff is unavailable")
    if not tariff.verified or not _has_exact_evidence(tariff):
        return PriceCalculation("unavailable", None, 0, False, "tariff provenance is not verified")
    if tariff.daily_max_agorot is not None and (
        not isinstance(tariff.daily_max_agorot, int)
        or isinstance(tariff.daily_max_agorot, bool)
        or tariff.daily_max_agorot < 0
    ):
        return PriceCalculation("unavailable", None, 0, False, "daily maximum is invalid")
    if tariff.daily_max_agorot is not None and (spans_midnight or duration_minutes > 24 * 60):
        return PriceCalculation("unavailable", None, 0, False, "daily maximum period is undefined")

    billed_hours = (duration_minutes + 59) // 60
    hourly_total = billed_hours * tariff.hourly_agorot
    total = hourly_total
    capped = False
    if tariff.daily_max_agorot is not None and total > tariff.daily_max_agorot:
        total = tariff.daily_max_agorot
        capped = True
    return PriceCalculation("exact", total, billed_hours, capped)


def _has_exact_evidence(tariff: Tariff) -> bool:
    return (
        bool(tariff.source)
        and tariff.currency == "ILS"
        and tariff.billing_unit == "hour"
        and tariff.billing_increment_minutes == 60
    )


def tariff_for_lot(lot: PublicLot) -> Tariff:
    """GIS rate fields have no verified unit, validity window, or billing rules."""
    rate = lot.tariff_day
    return Tariff(
        hourly_agorot=round(rate * 100) if rate is not None and isfinite(rate) else None,
    )


def billed_duration_minutes(seconds: float) -> int:
    """Preserve partial minutes so a billable second cannot be dropped."""
    return ceil(seconds / 60)
