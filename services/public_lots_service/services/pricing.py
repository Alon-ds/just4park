"""Conservative parking price calculations from verified tariff data."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, cast
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

CapPolicy = Literal["rolling_24_hours", "entry"]
LOCAL_TZ = ZoneInfo("Asia/Jerusalem")


@dataclass(frozen=True)
class PricingWindow:
    """Entry-time pricing window for a source-backed published estimate."""

    weekdays: tuple[int, ...]
    start_minute: int
    end_minute: int
    hourly_agorot: int | None = None
    first_hour_agorot: int | None = None
    billing_increment_minutes: int | None = None
    incremental_agorot: int | None = None
    fixed_entry_agorot: int | None = None
    overnight: bool = False
    # Default preserves the pre-window implementation, which priced by entry
    # window for the full stay. GIS windows set this explicitly from source text.
    continues_after_end: bool = True
    # A tariff-window boundary normally selects the entry rate; this flag is
    # reserved for source evidence that explicitly limits the stay through it.
    stay_valid_until_window_end: bool = False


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
    entry_fee_agorot: int | None = None
    entry_valid_minutes: int | None = None
    first_hour_agorot: int | None = None
    incremental_agorot: int | None = None
    free_stay_minutes: int = 0
    estimate_only: bool = False
    published_free: bool = False
    pricing_windows: tuple[PricingWindow, ...] = ()
    estimate_limitations: tuple[str, ...] = ()
    # An explicitly estimated one-hour quote by local entry hour. It never
    # implies billing behavior for any duration other than 60 minutes.
    hourly_estimates_by_hour: tuple[int | None, ...] | None = None
    # Policy v2 preserves source rules and the weekly entry schedule so an
    # estimate can be calculated for the requested duration without turning it
    # into a verified tariff.
    policy_rules: dict[str, dict[str, object]] | None = None
    policy_schedule: dict[str, list[dict[str, str]]] | None = None
    # Invented price of the demo lot: always "estimated", never a published tariff.
    demo: bool = False


@dataclass(frozen=True)
class PriceCalculation:
    """Result of pricing a stay: the status (exact, estimated or unavailable), the total in agorot
    (or None), the billed hours, whether the daily maximum capped it, and the reason, rule
    summary and limitations.
    """

    status: str
    total_agorot: int | None
    billed_hours: int
    capped_by_daily_maximum: bool
    reason: str | None = None
    rule_summary: str | None = None
    limitations: tuple[str, ...] = ()


def billable_minutes(duration: timedelta) -> int:
    """Return the length of a stay in whole minutes, rounding any started minute up."""
    return -(-duration // timedelta(minutes=1))


def calculate_price(
    *, duration_minutes: int, tariff: Tariff, arrival_at: datetime | None = None
) -> PriceCalculation:
    """Calculate the price of a stay and return a PriceCalculation.

    The status is "exact" (only for a verified tariff with full evidence), "estimated" (from
    published rules) or "unavailable". An unknown tariff never becomes "free": it gives
    "unavailable" with a reason. A stay of zero or negative minutes is unavailable too. Prices are
    in agorot (100 agorot = 1 shekel).
    """
    if duration_minutes <= 0:
        return PriceCalculation("unavailable", None, 0, False, "duration must be positive")
    if tariff.demo:
        return _calculate_demo_estimate(duration_minutes, tariff)
    if tariff.estimate_only:
        if tariff.policy_rules is not None and tariff.policy_schedule is not None:
            return _calculate_policy_estimate(
                duration_minutes=duration_minutes,
                arrival_at=arrival_at,
                tariff=tariff,
            )
        return _calculate_published_estimate(
            duration_minutes=duration_minutes,
            arrival_at=arrival_at,
            tariff=tariff,
        )
    if not tariff.verified or not _has_exact_evidence(tariff):
        return PriceCalculation("unavailable", None, 0, False, "tariff provenance is not verified")
    if tariff.entry_fee_agorot is not None:
        if (
            not isinstance(tariff.entry_fee_agorot, int)
            or isinstance(tariff.entry_fee_agorot, bool)
            or tariff.entry_fee_agorot < 0
            or not isinstance(tariff.entry_valid_minutes, int)
            or isinstance(tariff.entry_valid_minutes, bool)
            or tariff.entry_valid_minutes <= 0
            or not isinstance(tariff.free_stay_minutes, int)
            or isinstance(tariff.free_stay_minutes, bool)
            or tariff.free_stay_minutes < 0
            or tariff.free_stay_minutes > tariff.entry_valid_minutes
            or tariff.hourly_agorot is not None
            or tariff.daily_max_agorot is not None
        ):
            return PriceCalculation("unavailable", None, 0, False, "entry tariff is invalid")
        billed_hours = (duration_minutes + 59) // 60
        if duration_minutes <= tariff.free_stay_minutes:
            return PriceCalculation("exact", 0, billed_hours, False)
        if duration_minutes > tariff.entry_valid_minutes:
            return PriceCalculation(
                "unavailable", None, 0, False, "stay exceeds the verified entry tariff window"
            )
        return PriceCalculation("exact", tariff.entry_fee_agorot, billed_hours, False)

    if (
        not isinstance(tariff.hourly_agorot, int)
        or isinstance(tariff.hourly_agorot, bool)
        or tariff.hourly_agorot < 0
        or not isinstance(tariff.free_stay_minutes, int)
        or isinstance(tariff.free_stay_minutes, bool)
        or tariff.free_stay_minutes < 0
    ):
        return PriceCalculation("unavailable", None, 0, False, "hourly tariff is unavailable")
    cap = tariff.daily_max_agorot
    if cap is not None and (not isinstance(cap, int) or isinstance(cap, bool) or cap < 0):
        return PriceCalculation("unavailable", None, 0, False, "daily maximum is invalid")

    increment = tariff.billing_increment_minutes
    if (
        not isinstance(increment, int)
        or isinstance(increment, bool)
        or increment <= 0
        or increment > 60
        or 60 % increment != 0
        or (tariff.hourly_agorot * increment) % 60 != 0
    ):
        return PriceCalculation(
            "unavailable", None, 0, False, "hourly billing increment is invalid"
        )

    billed_hours = (duration_minutes + 59) // 60
    if duration_minutes <= tariff.free_stay_minutes:
        return PriceCalculation("exact", 0, billed_hours, False)
    hourly_total = _hourly_cost(duration_minutes, tariff.hourly_agorot, increment)
    if cap is None:
        total = hourly_total
    elif tariff.cap_policy == "entry":
        total = min(hourly_total, cap)
    elif tariff.cap_policy == "rolling_24_hours":
        days, remaining_minutes = divmod(duration_minutes, 24 * 60)
        daily_total = _hourly_cost(24 * 60, tariff.hourly_agorot, increment)
        remainder_total = _hourly_cost(remaining_minutes, tariff.hourly_agorot, increment)
        total = days * min(daily_total, cap) + min(remainder_total, cap)
    else:
        return PriceCalculation("unavailable", None, 0, False, "daily cap policy is unavailable")
    return PriceCalculation("exact", total, billed_hours, total < hourly_total)


def _calculate_demo_estimate(duration_minutes: int, tariff: Tariff) -> PriceCalculation:
    """Estimate the price at a demo lot: each started hour costs the hourly rate, capped per 24
    hours by the daily maximum. A demo tariff without both values gives "unavailable".
    """
    hourly, cap = tariff.hourly_agorot, tariff.daily_max_agorot
    if hourly is None or cap is None:
        return PriceCalculation("unavailable", None, 0, False, "demo tariff is incomplete")
    days, rest = divmod(duration_minutes, 24 * 60)
    rest_hours = (rest + 59) // 60
    total = days * min(24 * hourly, cap) + min(rest_hours * hourly, cap)
    hours = days * 24 + rest_hours
    return PriceCalculation(
        "estimated",
        total,
        hours,
        total < hours * hourly,
        rule_summary=(
            f"תעריף הדגמה: {hourly / 100:g} ₪ לכל שעה שהתחילה, עד {cap / 100:g} ₪ ל-24 שעות."
        ),
    )


def _calculate_published_estimate(
    *, duration_minutes: int, arrival_at: datetime | None, tariff: Tariff
) -> PriceCalculation:
    """Calculate only explicit published entry-time rules; never mark them exact."""
    parsed_source = urlsplit(tariff.source or "")
    if (
        parsed_source.scheme != "https"
        or not parsed_source.hostname
        or tariff.currency != "ILS"
        or arrival_at is None
        or arrival_at.tzinfo is None
        or tariff.free_stay_minutes < 0
    ):
        return PriceCalculation(
            "unavailable", None, 0, False, "published tariff evidence is incomplete"
        )

    if tariff.hourly_estimates_by_hour is not None:
        amounts = tariff.hourly_estimates_by_hour
        if len(amounts) != 24 or any(
            amount is not None
            and (not isinstance(amount, int) or isinstance(amount, bool) or amount < 0)
            for amount in amounts
        ):
            return PriceCalculation(
                "unavailable", None, 0, False, "hourly estimate grid is invalid"
            )
        if duration_minutes != 60:
            return PriceCalculation(
                "unavailable",
                None,
                0,
                False,
                "hourly estimate grid supports one-hour stays only",
                limitations=tariff.estimate_limitations,
            )
        if arrival_at is None:
            return PriceCalculation("unavailable", None, 0, False, "arrival time is required")
        amount = amounts[arrival_at.astimezone(LOCAL_TZ).hour]
        if amount is None:
            return PriceCalculation(
                "unavailable",
                None,
                0,
                False,
                "hourly estimate is missing for the arrival hour",
                limitations=tariff.estimate_limitations,
            )
        return PriceCalculation(
            "estimated",
            amount,
            1,
            False,
            rule_summary=(
                f"Estimated one-hour entry price at local hour "
                f"{arrival_at.astimezone(LOCAL_TZ).hour:02d}:00: {amount} agorot."
            ),
            limitations=tariff.estimate_limitations,
        )

    if tariff.published_free:
        if (
            tariff.hourly_agorot is not None
            or tariff.entry_fee_agorot is not None
            or tariff.pricing_windows
        ):
            return PriceCalculation(
                "unavailable", None, 0, False, "published free tariff is ambiguous"
            )
        return PriceCalculation(
            "estimated",
            0,
            (duration_minutes + 59) // 60,
            False,
            rule_summary="Published source states parking is free; entrance signage may differ.",
        )

    # GIS tariffs with explicit, time-independent billing rules can be estimated
    # without a published effective date. Their evidence remains unverified.
    if tariff.first_hour_agorot is not None or tariff.entry_fee_agorot is not None:
        if duration_minutes <= tariff.free_stay_minutes:
            return PriceCalculation(
                "estimated",
                0,
                0,
                False,
                rule_summary=f"Published free-stay threshold: up to {tariff.free_stay_minutes} minutes; it is not deducted from longer stays.",
            )
        if tariff.entry_fee_agorot is not None:
            if (
                tariff.first_hour_agorot is not None
                or tariff.incremental_agorot is not None
                or not isinstance(tariff.entry_valid_minutes, int)
                or isinstance(tariff.entry_valid_minutes, bool)
                or tariff.entry_valid_minutes <= 0
                or duration_minutes > tariff.entry_valid_minutes
            ):
                return PriceCalculation(
                    "unavailable", None, 0, False, "published entry tariff validity is unclear"
                )
            return PriceCalculation(
                "estimated",
                tariff.entry_fee_agorot,
                (duration_minutes + 59) // 60,
                False,
                rule_summary=f"Published fixed entry fee: {tariff.entry_fee_agorot} agorot, valid up to {tariff.entry_valid_minutes} minutes.",
            )
        increment = tariff.billing_increment_minutes
        if (
            not isinstance(tariff.first_hour_agorot, int)
            or isinstance(tariff.first_hour_agorot, bool)
            or tariff.first_hour_agorot < 0
            or not isinstance(tariff.incremental_agorot, int)
            or isinstance(tariff.incremental_agorot, bool)
            or tariff.incremental_agorot < 0
            or not isinstance(increment, int)
            or isinstance(increment, bool)
            or increment <= 0
            or increment > 60
        ):
            return PriceCalculation(
                "unavailable", None, 0, False, "published billing increment is unavailable"
            )
        total = tariff.first_hour_agorot
        if duration_minutes > 60:
            total += (
                (duration_minutes - 60 + increment - 1) // increment
            ) * tariff.incremental_agorot
        return PriceCalculation(
            "estimated",
            total,
            (duration_minutes + 59) // 60,
            False,
            rule_summary=(
                f"Published first-hour rate: {tariff.first_hour_agorot} agorot; "
                f"each additional started {increment}-minute interval: {tariff.incremental_agorot} agorot."
            ),
        )

    if not tariff.pricing_windows:
        return PriceCalculation(
            "unavailable", None, 0, False, "published tariff has no supported time window"
        )

    local_arrival = arrival_at.astimezone(LOCAL_TZ)
    minute = local_arrival.hour * 60 + local_arrival.minute
    window: PricingWindow | None = None
    for candidate in tariff.pricing_windows:
        if not 0 <= candidate.start_minute < 1440 or not 0 <= candidate.end_minute < 1440:
            continue
        if candidate.overnight:
            matches = (
                minute >= candidate.start_minute and local_arrival.weekday() in candidate.weekdays
            ) or (
                minute < candidate.end_minute
                and (local_arrival.weekday() - 1) % 7 in candidate.weekdays
            )
        else:
            matches = (
                local_arrival.weekday() in candidate.weekdays
                and candidate.start_minute <= minute < candidate.end_minute
            )
        if matches:
            window = candidate
            break
    if window is None:
        return PriceCalculation(
            "unavailable", None, 0, False, "published tariff does not cover this calendar window"
        )

    local_exit = local_arrival + timedelta(minutes=duration_minutes)

    def window_end() -> datetime:
        """The time the current pricing window ends: today, or tomorrow for an overnight window
        that started today.
        """
        ends_tomorrow = window.overnight and minute >= window.start_minute
        end_date = (
            local_arrival.date() + timedelta(days=1) if ends_tomorrow else local_arrival.date()
        )
        return datetime.combine(
            end_date,
            datetime.min.time().replace(
                hour=window.end_minute // 60,
                minute=window.end_minute % 60,
            ),
            tzinfo=LOCAL_TZ,
        )

    def different_window_starts_at_boundary(boundary: datetime) -> bool:
        """True when another pricing window that starts at the boundary has a different rate than
        the window the stay began in.
        """
        entry_rate = (
            window.hourly_agorot,
            window.first_hour_agorot,
            window.billing_increment_minutes,
            window.incremental_agorot,
            window.fixed_entry_agorot,
        )
        for candidate in tariff.pricing_windows:
            if candidate is window or not _window_matches(candidate, boundary):
                continue
            candidate_amounts = (
                candidate.hourly_agorot,
                candidate.first_hour_agorot,
                candidate.fixed_entry_agorot,
            )
            if not any(
                isinstance(amount, int) and not isinstance(amount, bool) and amount >= 0
                for amount in candidate_amounts
            ):
                continue
            other_rate = (
                candidate.hourly_agorot,
                candidate.first_hour_agorot,
                candidate.billing_increment_minutes,
                candidate.incremental_agorot,
                candidate.fixed_entry_agorot,
            )
            if other_rate != entry_rate:
                return True
        return False

    def transition_limitations(
        boundary: datetime, *, source_continues: bool | None = None
    ) -> tuple[str, ...]:
        """A warning to show when the stay runs past the end of the entry window into a window with
        a different rate, because the price assumes the entry rate continues. No warning when
        the stay ends before the boundary or the source says the rate continues.
        """
        continues = window.continues_after_end if source_continues is None else source_continues
        if local_exit <= boundary or continues:
            return ()
        if not different_window_starts_at_boundary(boundary):
            return ()
        return (
            "Assumed the tariff applicable at entry remains in effect through exit; the source does not define this day/night billing transition.",
        )

    if duration_minutes <= tariff.free_stay_minutes:
        return PriceCalculation(
            "estimated",
            0,
            0,
            False,
            rule_summary=f"Published free-stay threshold: up to {tariff.free_stay_minutes} minutes; it is not deducted from longer stays.",
        )

    if window.first_hour_agorot is not None:
        first = window.first_hour_agorot
        increment = window.billing_increment_minutes
        amount = window.incremental_agorot
        if (
            not isinstance(first, int)
            or isinstance(first, bool)
            or first < 0
            or not isinstance(increment, int)
            or isinstance(increment, bool)
            or increment <= 0
            or increment > 60
            or not isinstance(amount, int)
            or isinstance(amount, bool)
            or amount < 0
            or window.hourly_agorot is not None
            or window.fixed_entry_agorot is not None
        ):
            return PriceCalculation(
                "unavailable", None, 0, False, "published tiered window is invalid"
            )
        limit = window_end()
        limitations = transition_limitations(limit)
        if local_exit > limit and window.stay_valid_until_window_end:
            return PriceCalculation(
                "unavailable", None, 0, False, "published hourly window ends before exit"
            )
        if local_exit > limit and not window.continues_after_end and not limitations:
            return PriceCalculation(
                "unavailable", None, 0, False, "published hourly window ends before exit"
            )
        total = first
        if duration_minutes > 60:
            total += ((duration_minutes - 60 + increment - 1) // increment) * amount
        return PriceCalculation(
            "estimated",
            total,
            (duration_minutes + 59) // 60,
            False,
            rule_summary=(
                f"Published daytime rate: {first} agorot for the first hour or part; "
                f"each additional started {increment}-minute interval costs {amount} agorot."
                + (
                    " Entry-time rate is assumed through the day/night boundary."
                    if limitations
                    else ""
                )
            ),
            limitations=limitations,
        )

    if window.hourly_agorot is not None and window.fixed_entry_agorot is None:
        if window.hourly_agorot < 0:
            return PriceCalculation(
                "unavailable", None, 0, False, "published hourly tariff is invalid"
            )
        limit = window_end()
        limitations = transition_limitations(limit)
        if local_exit > limit and window.stay_valid_until_window_end:
            return PriceCalculation(
                "unavailable", None, 0, False, "published hourly window ends before exit"
            )
        if local_exit > limit and not window.continues_after_end and not limitations:
            return PriceCalculation(
                "unavailable", None, 0, False, "published hourly window ends before exit"
            )
        total = (window.hourly_agorot * duration_minutes + 59) // 60
        return PriceCalculation(
            "estimated",
            total,
            (duration_minutes + 59) // 60,
            False,
            rule_summary=(
                f"Published hourly rate: {window.hourly_agorot} agorot per hour, "
                "billed by actual elapsed minutes from entry time."
                + (
                    " Entry-time rate is assumed through the day/night boundary."
                    if limitations
                    else ""
                )
            ),
            limitations=limitations,
        )

    if window.fixed_entry_agorot is not None and window.hourly_agorot is None:
        limit = window_end()
        limitations = transition_limitations(limit, source_continues=False)
        if (
            window.fixed_entry_agorot < 0
            or local_exit > limit
            and window.stay_valid_until_window_end
            or local_exit > limit
            and not limitations
        ):
            return PriceCalculation(
                "unavailable", None, 0, False, "published entry tariff validity is unclear"
            )
        return PriceCalculation(
            "estimated",
            window.fixed_entry_agorot,
            (duration_minutes + 59) // 60,
            False,
            rule_summary=(
                f"Published fixed evening entry fee: {window.fixed_entry_agorot} agorot; "
                + (
                    "the estimate is limited to exit by the published validity time."
                    if window.stay_valid_until_window_end
                    else "the entry-time amount is assumed through the day/night boundary."
                    if limitations
                    else "the source gives no separate stay-validity limit."
                )
            ),
            limitations=limitations,
        )

    return PriceCalculation("unavailable", None, 0, False, "published tariff rule is ambiguous")


def _window_matches(window: PricingWindow, moment: datetime) -> bool:
    """True when the moment falls inside the pricing window: the right weekday and between its
    start and end minutes. An overnight window also covers the early hours of the next day.
    """
    minute = moment.hour * 60 + moment.minute
    if not 0 <= window.start_minute < 1440 or not 0 <= window.end_minute < 1440:
        return False
    if window.overnight:
        return (minute >= window.start_minute and moment.weekday() in window.weekdays) or (
            minute < window.end_minute and (moment.weekday() - 1) % 7 in window.weekdays
        )
    return moment.weekday() in window.weekdays and window.start_minute <= minute < window.end_minute


def _calculate_policy_estimate(
    *, duration_minutes: int, arrival_at: datetime | None, tariff: Tariff
) -> PriceCalculation:
    """Estimate the price from a tariff's weekly policy schedule, starting at the arrival time in
    local time. Requires a timezone-aware arrival and a tariff in shekels with an https source;
    otherwise the result is "unavailable" with the reason.
    """
    if arrival_at is None or arrival_at.tzinfo is None:
        return PriceCalculation("unavailable", None, 0, False, "arrival time is required")
    if tariff.currency != "ILS" or not tariff.source or not tariff.source.startswith("https://"):
        return PriceCalculation("unavailable", None, 0, False, "policy source is incomplete")
    local = arrival_at.astimezone(LOCAL_TZ)
    local_exit = (arrival_at + timedelta(minutes=duration_minutes)).astimezone(LOCAL_TZ)
    day_names = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    windows = (tariff.policy_schedule or {}).get(day_names[local.weekday()], [])
    minute = local.hour * 60 + local.minute
    selected: dict[str, object] | None = None
    selected_window: dict[str, str] | None = None
    for window in windows:
        start = _clock_minutes(window.get("start"))
        end = _clock_minutes(window.get("end"))
        if start is None or end is None:
            continue
        if (start <= minute < end) if start < end else (minute >= start or minute < end):
            selected = (tariff.policy_rules or {}).get(window.get("rule_id", ""))
            selected_window = window
            break
    if selected is None:
        return PriceCalculation("unavailable", None, 0, False, "no applicable policy window")
    kind = selected.get("kind")
    billed_hours = (duration_minutes + 59) // 60
    if kind == "first_hour_then_15min":
        first = selected.get("first_hour_agorot", selected.get("amount_agorot"))
        increment = selected.get("additional_15min_agorot")
        if not all(
            isinstance(value, int) and not isinstance(value, bool) and value >= 0
            for value in (first, increment)
        ):
            return PriceCalculation(
                "unavailable", None, 0, False, "first-hour policy is incomplete"
            )
        first = cast(int, first)
        increment = cast(int, increment)
        total = (
            first
            if duration_minutes <= 60
            else first + ((duration_minutes - 60 + 14) // 15) * increment
        )
        summary = f"Estimated first hour {first} agorot, then {increment} agorot per 15 minutes."
    elif kind in {"rolling_24h_entry", "fixed_daily_entry"}:
        amount = selected.get("amount_agorot")
        if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0:
            return PriceCalculation(
                "unavailable", None, 0, False, "daily entry policy is incomplete"
            )
        total = ((duration_minutes + 1439) // 1440) * amount
        summary = f"Estimated {amount} agorot per 24-hour entry period."
    elif kind in {"flat_until_window_end", "flat_during_open_hours"}:
        amount = selected.get("amount_agorot")
        if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0:
            return PriceCalculation(
                "unavailable", None, 0, False, "flat policy amount is unavailable"
            )
        if kind == "flat_during_open_hours" and selected_window is not None:
            end = _clock_minutes(selected_window.get("end"))
            exit_minute = local_exit.hour * 60 + local_exit.minute
            if (
                end is not None
                and end < 1440
                and (local_exit.date() != local.date() or exit_minute > end)
            ):
                return PriceCalculation(
                    "unavailable", None, 0, False, "stay exceeds published opening hours"
                )
        total = amount
        summary = f"Estimated flat entry price: {amount} agorot."
    elif kind == "hourly_actual_minutes":
        amount = selected.get("amount_agorot")
        if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0:
            return PriceCalculation(
                "unavailable", None, 0, False, "hourly policy amount is unavailable"
            )
        increment = selected.get("billing_increment_minutes", selected.get("increment_minutes", 15))
        if not isinstance(increment, int) or isinstance(increment, bool) or increment <= 0:
            return PriceCalculation(
                "unavailable", None, 0, False, "hourly billing increment is unavailable"
            )
        total = ((duration_minutes + increment - 1) // increment) * amount * increment // 60
        cap = selected.get("daily_cap_agorot")
        if isinstance(cap, int) and not isinstance(cap, bool) and cap >= 0:
            total = min(total, ((duration_minutes + 1439) // 1440) * cap)
        summary = (
            f"Estimated average price: {amount} agorot per hour."
            if selected.get("origin") == "product_average_assumption"
            else f"Estimated hourly price: {amount} agorot per hour."
        )
    elif kind == "free_parking":
        total = 0
        summary = "Estimated free parking; signage and applicability control."
    else:
        return PriceCalculation("unavailable", None, 0, False, "policy rule is unsupported")
    total = cast(int, total)
    return PriceCalculation(
        "estimated",
        total,
        billed_hours,
        False,
        rule_summary=summary,
        limitations=("Pricing policy v2 is source-backed but not formally verified.",),
    )


def _clock_minutes(value: object) -> int | None:
    """Convert "HH:MM" (or "24:00") to minutes after midnight; None for anything else."""
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d|24:00", value):
        return None
    hour, minute = (int(part) for part in value.split(":"))
    return hour * 60 + minute


def _has_exact_evidence(tariff: Tariff) -> bool:
    """Require source evidence plus exactly described hourly or entry billing."""
    hourly_billing = (
        tariff.billing_unit == "hour"
        and isinstance(tariff.billing_increment_minutes, int)
        and not isinstance(tariff.billing_increment_minutes, bool)
        and tariff.billing_increment_minutes > 0
        and tariff.billing_increment_minutes <= 60
        and 60 % tariff.billing_increment_minutes == 0
    )
    entry_billing = (
        tariff.billing_unit == "entry"
        and isinstance(tariff.entry_fee_agorot, int)
        and not isinstance(tariff.entry_fee_agorot, bool)
        and isinstance(tariff.entry_valid_minutes, int)
        and not isinstance(tariff.entry_valid_minutes, bool)
        and tariff.entry_valid_minutes > 0
    )
    return bool(tariff.source) and tariff.currency == "ILS" and (hourly_billing or entry_billing)


def _hourly_cost(duration_minutes: int, hourly_agorot: int, increment_minutes: int) -> int:
    """Price a stay by whole billing steps (for example 15-minute steps).

    A started step is charged in full. The price of one step is the hourly rate times the step
    length divided by 60, rounded down to a whole agora.
    """
    billed_increments = (duration_minutes + increment_minutes - 1) // increment_minutes
    amount_per_increment = hourly_agorot * increment_minutes // 60
    return billed_increments * amount_per_increment


def applied_tariff_rules(
    *, duration_minutes: int, tariff: Tariff, calculation: PriceCalculation
) -> list[str]:
    """Return short sentences that explain which tariff rules were used for the price.

    For example: the free grace period, the fixed entry fee, the hourly rate and the number of steps
    billed, and the daily maximum if it applied. Returns an empty list when the price is
    unavailable.
    """
    if calculation.status not in {"exact", "estimated"}:
        return []
    if calculation.status == "estimated":
        return [calculation.rule_summary] if calculation.rule_summary else []
    if tariff.billing_unit == "entry":
        if duration_minutes <= tariff.free_stay_minutes:
            return [
                f"Free grace period applies for stays up to {tariff.free_stay_minutes} minutes."
            ]
        return [
            f"Fixed entry fee: {tariff.entry_fee_agorot} agorot for up to "
            f"{tariff.entry_valid_minutes} minutes."
        ]

    if duration_minutes <= tariff.free_stay_minutes:
        return [f"Free grace period applies for stays up to {tariff.free_stay_minutes} minutes."]

    increment = tariff.billing_increment_minutes
    if increment is None or tariff.hourly_agorot is None:
        return []
    count = (duration_minutes + increment - 1) // increment
    increment_cost = tariff.hourly_agorot * increment // 60
    rules = [f"Hourly rate: {tariff.hourly_agorot} agorot per hour."]
    rules.append(
        f"Billed {count} increments of {increment} minutes at {increment_cost} agorot each."
    )
    if calculation.capped_by_daily_maximum and tariff.daily_max_agorot is not None:
        policy = tariff.cap_policy or "unspecified"
        rules.append(f"Applied {policy} cap: {tariff.daily_max_agorot} agorot.")
    return rules
