"""Conservative parking price calculations from verified tariff data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

CapPolicy = Literal["rolling_24_hours", "entry"]


@dataclass(frozen=True)
class Tariff:
    """A parking tariff with explicit provenance and billing semantics.

    All fields default to safe/unknown values.  An exact calculation requires
    verified=True and all four provenance fields to be populated.
    """

    hourly_agorot: int | None
    daily_max_agorot: int | None = None
    # Fail-closed: unverified by default so callers must opt in explicitly.
    verified: bool = False
    source: str | None = None
    currency: str | None = None
    billing_unit: str | None = None
    billing_increment_minutes: int | None = None
    cap_policy: CapPolicy | None = None


@dataclass(frozen=True)
class PriceCalculation:
    status: str
    total_agorot: int | None
    billed_hours: int
    capped_by_daily_maximum: bool
    reason: str | None = None


def billable_minutes(duration: timedelta) -> int:
    """Round any partial minute up using the full elapsed-time precision."""
    return -(-duration // timedelta(minutes=1))


def calculate_price(*, duration_minutes: int, tariff: Tariff) -> PriceCalculation:
    """Calculate a conservative estimate; unknown tariffs never become free."""
    if duration_minutes <= 0:
        return PriceCalculation("unavailable", None, 0, False, "duration must be positive")
    if not tariff.verified or not _has_exact_evidence(tariff):
        return PriceCalculation("unavailable", None, 0, False, "tariff provenance is not verified")
    if (
        not isinstance(tariff.hourly_agorot, int)
        or isinstance(tariff.hourly_agorot, bool)
        or tariff.hourly_agorot < 0
    ):
        return PriceCalculation("unavailable", None, 0, False, "hourly tariff is unavailable")
    cap = tariff.daily_max_agorot
    if cap is not None and (not isinstance(cap, int) or isinstance(cap, bool) or cap < 0):
        return PriceCalculation("unavailable", None, 0, False, "daily maximum is invalid")

    billed_hours = (duration_minutes + 59) // 60
    hourly_total = billed_hours * tariff.hourly_agorot
    if cap is None:
        total = hourly_total
    elif tariff.cap_policy == "entry":
        total = min(hourly_total, cap)
    elif tariff.cap_policy == "rolling_24_hours":
        days, remaining_hours = divmod(billed_hours, 24)
        total = days * min(24 * tariff.hourly_agorot, cap) + min(
            remaining_hours * tariff.hourly_agorot, cap
        )
    else:
        return PriceCalculation("unavailable", None, 0, False, "daily cap policy is unavailable")
    return PriceCalculation("exact", total, billed_hours, total < hourly_total)


def _has_exact_evidence(tariff: Tariff) -> bool:
    """All provenance fields required for an exact hourly calculation."""
    return (
        bool(tariff.source)
        and tariff.currency == "ILS"
        and tariff.billing_unit == "hour"
        and tariff.billing_increment_minutes == 60
    )
