"""Experimental, offline contextual demand estimation; not live availability."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from math import isfinite
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Asia/Jerusalem")
PRIOR_WEIGHT = 5.0
MIN_HISTORY_DAYS = 3
HISTORY_WINDOW = timedelta(days=90)
MAX_HORIZON = timedelta(days=7)
STATUS_VALUES = {"AVAILABLE": 0.25, "LIMITED": 0.75, "FULL": 1.0}


class Area(StrEnum):
    """The kind of area around a lot, which shapes when it is busy: office, beach, retail,
    residential or unknown.
    """

    OFFICE = "office"
    BEACH = "beach"
    RETAIL = "retail"
    RESIDENTIAL = "residential"
    UNKNOWN = "unknown"


class CalendarKind(StrEnum):
    """The kind of day: regular, holiday eve, holiday, Yom Kippur, school break or unknown."""

    REGULAR = "regular"
    HOLIDAY_EVE = "holiday_eve"
    HOLIDAY = "holiday"
    YOM_KIPPUR = "yom_kippur"
    SCHOOL_BREAK = "school_break"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Context:
    """The situation of a lot at a time: the lot, the time, its area type, the kind of day, and
    optional rain and holiday code. The time must have a time zone, rain must be a non-negative
    number, and a holiday needs a holiday code.
    """

    lot_id: str
    at: datetime
    area: Area
    calendar: CalendarKind
    rain_mm: float | None = None
    holiday_code: str | None = None

    def __post_init__(self) -> None:
        """Validate the context: the time has a time zone, the rain is a finite non-negative
        number, and a holiday or holiday eve has a holiday code.
        """
        if self.at.utcoffset() is None:
            raise ValueError("Context timestamp must be timezone-aware")
        if self.rain_mm is not None and (not isfinite(self.rain_mm) or self.rain_mm < 0):
            raise ValueError("Rain must be finite and nonnegative")
        if self.calendar in (CalendarKind.HOLIDAY, CalendarKind.HOLIDAY_EVE):
            if not self.holiday_code:
                raise ValueError("Holiday and holiday eve require an explicit holiday code")


@dataclass(frozen=True)
class Observation:
    """A past reading of a lot together with its context, the time it was fetched, its status and
    its source.
    """

    context: Context
    fetched_at: datetime
    status: str
    source: str

    def __post_init__(self) -> None:
        """Validate that the fetch time has a time zone."""
        if self.fetched_at.utcoffset() is None:
            raise ValueError("Fetch timestamp must be timezone-aware")


@dataclass(frozen=True)
class DemandEstimate:
    """Result of the contextual estimate: a demand index (a heuristic occupancy level, not a
    probability or a count of spots), its source, the number of days of evidence, and the
    reasons.
    """

    # A heuristic ordinal occupancy index, NOT a calibrated probability or spot count.
    demand_index: float | None
    source: str
    evidence_days: int
    reasons: tuple[str, ...]


def _prior(context: Context) -> tuple[float | None, tuple[str, ...]]:
    """Starting guess of the demand index from rules of thumb about the area, weekday, hour,
    holiday and rain (for example offices are busy on workdays and beaches on weekends). The
    numbers are hypotheses, not measured values. Returns None for an unknown area or a special
    or unknown day.
    """
    local = context.at.astimezone(LOCAL_TZ)
    weekday, hour = local.weekday(), local.hour
    kind = context.calendar
    if kind in (CalendarKind.UNKNOWN, CalendarKind.YOM_KIPPUR):
        return None, ("calendar_unknown_or_special_day",)
    if context.area == Area.UNKNOWN:
        return None, ("area_unknown",)

    # These coefficients are explicit hypotheses, not fitted or validated measurements.
    holiday = kind == CalendarKind.HOLIDAY
    eve = kind == CalendarKind.HOLIDAY_EVE
    friday = weekday == 4
    saturday = weekday == 5
    workday = not (friday or saturday or holiday or eve)
    daytime = 8 <= hour < 18
    reasons = [f"area:{context.area}", f"calendar:{kind}", f"weekday:{weekday}"]
    if context.area == Area.OFFICE:
        value = 0.75 if workday and 8 <= hour < 17 else 0.25
    elif context.area == Area.BEACH:
        peak = (friday or saturday or holiday or kind == CalendarKind.SCHOOL_BREAK) and daytime
        value = 0.75 if peak else 0.45 if daytime else 0.25
        if context.rain_mm is not None and context.rain_mm >= 1.0:
            value -= 0.15
            reasons.append("hypothesis:rain_reduces_beach_demand")
    elif context.area == Area.RETAIL:
        value = 0.75 if (friday or eve) and 9 <= hour < 15 else 0.5
    else:
        value = 0.75 if hour >= 19 or hour < 7 else 0.45
    if context.rain_mm is None:
        reasons.append("weather_missing")
    return value, tuple(reasons)


def _bucket(context: Context) -> tuple[object, ...]:
    """The key used to group past observations that are alike: the kind of day, holiday code,
    weekday (only for regular days and school breaks), hour, area, and for beaches whether it
    rained. Different holidays and rainy or dry beach days are never mixed.
    """
    local = context.at.astimezone(LOCAL_TZ)
    # Do not pool different named holidays, or rain and dry beach observations.
    weekday = (
        local.weekday()
        if context.calendar in (CalendarKind.REGULAR, CalendarKind.SCHOOL_BREAK)
        else None
    )
    rain: bool | None = None
    if context.area == Area.BEACH and context.rain_mm is not None:
        rain = context.rain_mm >= 1.0
    return (context.calendar, context.holiday_code, weekday, local.hour, context.area, rain)


def estimate_demand(
    context: Context, issued_at: datetime, observations: Iterable[Observation] = ()
) -> DemandEstimate:
    """Estimate how busy a lot is (a "demand index", not a probability) for a given situation.

    It mixes two things: a rule-of-thumb starting guess (the prior, from area, weekday, hour,
    holiday and rain) and the average of similar past days (same kind of day and hour, from the last
    90 days, one value per day). With fewer than 3 days of history it returns the prior only. With 3
    or more days it blends them, where the prior counts like 5 days.

    If the kind of day is unknown it returns no estimate. The arrival must be within the next 7
    days. The caller supplies the calendar, area and weather. This is an experiment; do not use it
    to replace a live status.
    """
    if issued_at.utcoffset() is None:
        raise ValueError("Issue timestamp must be timezone-aware")
    if not timedelta(0) < context.at - issued_at <= MAX_HORIZON:
        raise ValueError("Arrival must be in the next seven days")

    prior, reasons = _prior(context)
    latest: dict[datetime, Observation] = {}
    for obs in observations:
        at = obs.context.at
        if obs.context.lot_id != context.lot_id or obs.source != "live":
            continue
        if not issued_at - HISTORY_WINDOW <= at <= obs.fetched_at <= issued_at:
            continue
        previous = latest.get(at)
        if previous is None or obs.fetched_at >= previous.fetched_at:
            latest[at] = obs

    daily: dict[date, list[float]] = defaultdict(list)
    bucket = _bucket(context)
    for obs in latest.values():
        if obs.status not in STATUS_VALUES or _bucket(obs.context) != bucket:
            continue
        day = obs.context.at.astimezone(LOCAL_TZ).date()
        daily[day].append(STATUS_VALUES[obs.status])

    days = len(daily)
    if context.calendar == CalendarKind.UNKNOWN:
        return DemandEstimate(None, "unavailable", days, reasons)
    if days < MIN_HISTORY_DAYS:
        source = "heuristic" if prior is not None else "unavailable"
        return DemandEstimate(prior, source, days, reasons + ("insufficient_history_days",))

    empirical = sum(sum(values) / len(values) for values in daily.values()) / days
    if prior is None:
        return DemandEstimate(empirical, "historical", days, reasons)
    estimate = (PRIOR_WEIGHT * prior + days * empirical) / (PRIOR_WEIGHT + days)
    return DemandEstimate(estimate, "hybrid", days, reasons)
