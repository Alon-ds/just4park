"""Conservative normalization of public tariff text from Tel Aviv GIS layer 970.

Amounts and billing descriptions are parsed only when their wording is explicit.
Calendar schedules, effective dates, and conditional discounts remain evidence;
this module does not turn them into a quote or an exact tariff.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

_PRICE_FIELDS = (
    "tariff_day_text",
    "tariff_day_window",
    "tariff_night_text",
    "tariff_night_window",
    "tariff_daily_text",
    "tariff_daily_window",
)
_ALL_FIELDS = (
    *_PRICE_FIELDS,
    "tariff_monthly_day_text",
    "tariff_monthly_day_window",
    "tariff_monthly_night_text",
    "tariff_monthly_night_window",
    "tariff_notes",
    "opening_hours",
    "status",
    "source_imported_at",
)
_AMOUNT = r"(\d+(?:[.,]\d{1,2})?)\s*(?:₪|ש['\"]?ח|שח)"
_MONEY_RE = re.compile(_AMOUNT)
_NEGATIVE_MONEY_RE = re.compile(r"-\s*\d+(?:[.,]\d{1,2})?\s*(?:₪|ש['\"]?ח|שח)")
_FIRST_HOUR_RE = re.compile(r"לשעה\s+ראשונה\s+או\s+חלק\s+ממנה\s+" + _AMOUNT)
_INCREMENT_RE = re.compile(r"כל\s*(?:¼|1/4|רבע)\s*שעה\s+נוספת\s+או\s+חלק\s+ממנה\s+" + _AMOUNT)
_FIXED_ENTRY_RE = re.compile(
    r"(?:(?:תעריף\s+)?ל?כניסה\s+חד(?:\s|־|-)?פעמית|חד(?:\s|־|-)?פעמי)\s*" + _AMOUNT
)
_HOURLY_RE = re.compile(_AMOUNT + r"\s*לשעה")
_DAILY_MAX_RE = re.compile(r"מקסימום\s+ליום\s*" + _AMOUNT)
_VALID_HOURS_RE = re.compile(r"(?:תקף|תוקף)\s*ל[- ]?\s*(\d+)\s*שעות?")
_FREE_STAY_RE = re.compile(
    r"(?:השהי[יה]|שהיה)\s+בחניון\s+עד\s*(\d+)\s*דקות?\s*(?:ללא\s+תשלום|חינם)"
    r"|עד\s*(\d+)\s*דקות\s*(?:ללא\s+תשלום|חינם)"
)
_EXPLICIT_FREE_RE = re.compile(r"ללא\s+תשלום|חינם")
_RESIDENT_PERCENT_RE = re.compile(
    r"הנחת\s+תושב(?:ים)?(?:\s+בסך)?\s*(\d{1,2})\s*%" r"|(?:(\d{1,2})\s*%\s*הנחה[^%]{0,40}תושב)"
)
_WINDOW_FIELD = {
    "tariff_day_text": "tariff_day_window",
    "tariff_night_text": "tariff_night_window",
    "tariff_daily_text": "tariff_daily_window",
}
_DAY_RANGE_RE = re.compile(r"(?:בימים|ימים)\s*([אבגדהוש])(?:[׳'`\"״])?\s*[-–־]\s*([אבגדהוש])")
_DAY_SELECTOR_RE = re.compile(
    r"(?:(?:בימים|ימים)\s*([אבגדהוש])(?:[׳'`\"״])?\s*[-–־]\s*([אבגדהוש])"
    r"|בימי\s*([אבגדהוש])(?:[׳'`\"״])?|שבת(?:\s+ו/או\s+חג)?)"
)
_TIME_RANGE_RE = re.compile(
    r"(?P<start>\d{1,2}:\d{2})(?:\s*(?:בבוקר|בערב|בלילה|אחר הצהריים))?\s*"
    r"(?:ועד|עד|[-–])\s*(?:(?:השעה|שעה)\s*)?(?P<end>\d{1,2}:\d{2})"
)
_DAY_NUMBERS = {"א": 6, "ב": 0, "ג": 1, "ד": 2, "ה": 3, "ו": 4, "ש": 5}
_SAME_DAY_FIXED_RE = re.compile(r"משעה\s*(\d{1,2}:\d{2})\s*כניסה\s+חד\s+פעמית")
_FRIDAY_SATURDAY_FIXED_RE = re.compile(
    r"(?:בימי\s+)?(?:יום\s+)?שישי\s*(?:,|ו)\s*(?:יום\s+)?שבת"
    r"|(?:^|[.\s‡])ו\s*[-–]\s*ש\s+כניסה\s+חד\s+פעמית"
)


def _calendar_schedule_segments(source: str) -> list[tuple[tuple[int, ...], int, int]]:
    """Split a tariff text into segments of (weekdays, start minute, end minute): each day selector
    in the text is paired with the first time range that follows it.
    """
    cycle = (6, 0, 1, 2, 3, 4, 5)
    selectors = list(_DAY_SELECTOR_RE.finditer(source))
    segments: list[tuple[tuple[int, ...], int, int]] = []
    for index, selector in enumerate(selectors):
        end = selectors[index + 1].start() if index + 1 < len(selectors) else len(source)
        time_match = _TIME_RANGE_RE.search(source, selector.end(), end)
        if time_match is None:
            continue
        first_day, last_day, single_day = selector.groups()
        weekdays: tuple[int, ...]
        if single_day:
            weekdays = (_DAY_NUMBERS[single_day],)
        elif "שבת" in selector.group(0):
            weekdays = (5,)
        elif first_day in _DAY_NUMBERS and last_day in _DAY_NUMBERS:
            first_index = cycle.index(_DAY_NUMBERS[first_day])
            last_index = cycle.index(_DAY_NUMBERS[last_day])
            weekdays = cycle[first_index : last_index + 1] if first_index <= last_index else ()
        else:
            weekdays = ()
        try:
            start_h, start_m = (int(part) for part in time_match.group("start").split(":"))
            end_h, end_m = (int(part) for part in time_match.group("end").split(":"))
            start, finish = start_h * 60 + start_m, end_h * 60 + end_m
        except (TypeError, ValueError):
            continue
        if weekdays and 0 <= start < 1440 and 0 <= finish < 1440:
            segment = (tuple(weekdays), start, finish)
            if segment not in segments:
                segments.append(segment)
    return segments


@dataclass(frozen=True)
class NormalizedGISTariff:
    """The result of reading a GIS tariff: the rules found and the original text.

    `parseable` means the text was understood. It does not mean the price can be calculated safely.
    """

    status: str
    rules: tuple[dict[str, Any], ...]
    discount_conditions: tuple[dict[str, Any], ...]
    missing_rules: tuple[str, ...]
    estimated_calculation_ready: bool = False


def _text(value: Any) -> str:
    """The string stripped of spaces, or an empty string when the value is not a string."""
    return value.strip() if isinstance(value, str) else ""


def _has_calendar_window(rule: Mapping[str, Any]) -> bool:
    """True when the rule has a non-empty calendar window text (letters or digits)."""
    texts = [rule.get("window_text", "")]
    windows = rule.get("window_texts", [])
    if isinstance(windows, list | tuple):
        texts.extend(windows)
    return any(isinstance(value, str) and any(char.isalnum() for char in value) for value in texts)


def _has_explicit_day_night_pair(values: Mapping[str, str], rules: list[dict[str, Any]]) -> bool:
    """Return True if the GIS fields clearly say there is a different day price and night price on
    named weekdays (in one field or split over several).
    """
    hourly = [rule for rule in rules if rule.get("type") == "first_hour_increment"]
    fixed = [rule for rule in rules if rule.get("type") == "fixed_entry"]
    free = [rule for rule in rules if rule.get("type") == "free_stay"]
    if len(hourly) != 1 or len(fixed) != 1 or len(free) > 1 or len(rules) != 2 + len(free):
        return False
    hour_rule, fixed_rule = hourly[0], fixed[0]
    metadata = {"source_component", "source_components", "window_text", "window_texts"}
    hour_components = hour_rule.get("source_components")
    fixed_components = fixed_rule.get("source_components")
    if (
        not isinstance(hour_components, list)
        or len(hour_components) != 1
        or hour_components[0] not in {"tariff_day_text", "tariff_day_window"}
        or not isinstance(fixed_components, list)
        or not fixed_components
        or len(fixed_components) != len(set(fixed_components))
        or any(
            component
            not in {
                "tariff_day_text",
                "tariff_day_window",
                "tariff_night_text",
                "tariff_night_window",
            }
            for component in fixed_components
        )
        or set(hour_rule) - metadata
        != {"type", "first_hour_agorot", "increment_minutes", "increment_agorot"}
        or set(fixed_rule) - metadata != {"type", "amount_agorot"}
    ):
        return False
    first = hour_rule.get("first_hour_agorot")
    increment = hour_rule.get("increment_minutes")
    increment_amount = hour_rule.get("increment_agorot")
    amount = fixed_rule.get("amount_agorot")
    if (
        any(
            not isinstance(value, int) or isinstance(value, bool) or value < 0
            for value in (first, increment_amount, amount)
        )
        or not isinstance(increment, int)
        or isinstance(increment, bool)
        or not 1 <= increment <= 60
    ):
        return False
    if free and (
        set(free[0]) != {"type", "minutes"}
        or not isinstance(free[0].get("minutes"), int)
        or isinstance(free[0].get("minutes"), bool)
        or free[0]["minutes"] < 0
    ):
        return False

    day_source = " ".join(
        values.get(key, "") for key in ("tariff_day_text", "tariff_day_window")
    ).strip()
    night_source = " ".join(
        values.get(key, "") for key in ("tariff_night_text", "tariff_night_window")
    ).strip()
    day_segments = _calendar_schedule_segments(day_source)
    night_segments = _calendar_schedule_segments(night_source)
    if not night_segments and not night_source:
        weekday_groups = {match.groups() for match in _DAY_RANGE_RE.finditer(day_source)}
        day_times = list(_TIME_RANGE_RE.finditer(day_source))
        if len(weekday_groups) == 1 and len(day_times) == 2 and "למחרת" in day_source:
            cycle = (6, 0, 1, 2, 3, 4, 5)
            first_day, last_day = next(iter(weekday_groups))
            first_index, last_index = (
                cycle.index(_DAY_NUMBERS[first_day]),
                cycle.index(_DAY_NUMBERS[last_day]),
            )
            weekdays = cycle[first_index : last_index + 1] if first_index <= last_index else ()
            if weekdays:
                day_start = int(day_times[0].group("start").split(":")[0]) * 60 + int(
                    day_times[0].group("start").split(":")[1]
                )
                day_end = int(day_times[0].group("end").split(":")[0]) * 60 + int(
                    day_times[0].group("end").split(":")[1]
                )
                night_start = int(day_times[1].group("start").split(":")[0]) * 60 + int(
                    day_times[1].group("start").split(":")[1]
                )
                night_end = int(day_times[1].group("end").split(":")[0]) * 60 + int(
                    day_times[1].group("end").split(":")[1]
                )
                if night_start == day_end and night_end == day_start and night_start > night_end:
                    day_segments = [(weekdays, day_start, day_end)]
                    night_segments = [(weekdays, night_start, night_end)]
    first_hour_text = _FIRST_HOUR_RE.search(day_source)
    fixed_context = night_source or day_source
    fixed_text = _FIXED_ENTRY_RE.search(fixed_context)
    if not day_segments or not night_segments or first_hour_text is None or fixed_text is None:
        return False
    day_by_weekday: dict[int, tuple[int, int]] = {}
    for weekdays, start, end in day_segments:
        if start >= end:
            return False
        for weekday in weekdays:
            if weekday in day_by_weekday:
                return False
            day_by_weekday[weekday] = (start, end)
    night_by_weekday: dict[int, tuple[int, int]] = {}
    for weekdays, start, end in night_segments:
        for weekday in weekdays:
            if weekday in night_by_weekday:
                return False
            night_by_weekday[weekday] = (start, end)
    for weekday, (start, end) in day_by_weekday.items():
        night = night_by_weekday.get(weekday)
        if night is None or end != night[0] or start != night[1] or night[0] <= night[1]:
            return False
    return all(
        weekday in day_by_weekday or (end <= start and (end != start or weekday == 5))
        for weekday, (start, end) in night_by_weekday.items()
    ) and all(weekday in night_by_weekday for weekday in day_by_weekday)


def _has_bounded_day_and_entry_schedule(
    values: Mapping[str, str], rules: list[dict[str, Any]]
) -> bool:
    """Return True if the entry price in the GIS fields is clearly limited to the selected calendar
    day.
    """
    hourly = [rule for rule in rules if rule.get("type") == "first_hour_increment"]
    fixed = [rule for rule in rules if rule.get("type") == "fixed_entry"]
    free = [rule for rule in rules if rule.get("type") == "free_stay"]
    if len(hourly) != 1 or len(fixed) != 1 or len(free) > 1:
        return False
    components = fixed[0].get("source_components")
    if not isinstance(components, list) or not components:
        return False
    fixed_source = " ".join(values.get(key, "") for key in components if isinstance(key, str))
    hourly_components = hourly[0].get("source_components")
    if not isinstance(hourly_components, list) or not hourly_components:
        return False
    hourly_source = " ".join(
        values.get(key, "") for key in hourly_components if isinstance(key, str)
    )
    segments = _calendar_schedule_segments(hourly_source)
    if not segments:
        return False
    fixed_starts = {
        int(match.group(1).split(":")[0]) * 60 + int(match.group(1).split(":")[1])
        for match in _SAME_DAY_FIXED_RE.finditer(fixed_source)
    }
    bounded_evening = any(end in fixed_starts for _, _, end in segments)
    weekend = _FRIDAY_SATURDAY_FIXED_RE.search(fixed_source) is not None
    return bounded_evening or weekend


def _agorot(value: str) -> int | None:
    """Convert a shekel amount in text (a comma is accepted as the decimal point) to whole agorot.
    None when it is invalid, negative or has fractions of an agora.
    """
    try:
        amount = Decimal(value.replace(",", "."))
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount < 0:
        return None
    agorot = amount * 100
    if agorot != agorot.to_integral_value():
        return None
    return int(agorot)


def _amount(match: re.Match[str], group: int = 1) -> int | None:
    """The amount of a regular-expression match group, in agorot (None when invalid)."""
    return _agorot(match.group(group))


def _append_rule(
    rules: list[dict[str, Any]],
    rule: dict[str, Any],
    *,
    component: str,
    window_text: str,
) -> None:
    """Add a rule to the list, unless an identical rule is already there; in that case only the
    source components and window texts of the new one are merged into the existing rule.
    """
    comparable = {
        key: value
        for key, value in rule.items()
        if key not in {"source_component", "window_text", "source_components", "window_texts"}
    }
    for existing in rules:
        existing_comparable = {
            key: value
            for key, value in existing.items()
            if key not in {"source_component", "window_text", "source_components", "window_texts"}
        }
        if existing_comparable != comparable:
            continue
        components = list(existing.get("source_components", []))
        if existing.get("source_component") and existing["source_component"] not in components:
            components.append(existing["source_component"])
        if component not in components:
            components.append(component)
        windows = list(existing.get("window_texts", []))
        if existing.get("window_text") and existing["window_text"] not in windows:
            windows.append(existing["window_text"])
        if window_text and window_text not in windows:
            windows.append(window_text)
        existing.pop("source_component", None)
        existing.pop("window_text", None)
        existing["source_components"] = components
        if windows:
            existing["window_texts"] = windows
        return
    rule["source_components"] = [component]
    if window_text:
        rule["window_texts"] = [window_text]
    rules.append(rule)


def normalize_gis_tariff(fields: Mapping[str, Any]) -> NormalizedGISTariff:
    """Read the price text fields of a municipal GIS lot and turn them into clear rules.

    It understands only patterns that are stated explicitly: a first hour plus quarter-hour steps, a
    fixed entry fee, and an hourly rate by actual minutes with a stated daily maximum. Day/night
    windows are kept as written, and not interpreted. Anything unclear stays "unknown" instead of
    being guessed.
    """
    values = {key: _text(fields.get(key)) for key in _ALL_FIELDS}
    has_price_text = any(values[key] for key in _PRICE_FIELDS)
    has_any_tariff_text = has_price_text or any(
        values[key]
        for key in (
            "tariff_monthly_day_text",
            "tariff_monthly_night_text",
            "tariff_notes",
        )
    )
    if not has_any_tariff_text:
        return NormalizedGISTariff("missing", (), (), ("published pricing text",))

    rules: list[dict[str, Any]] = []
    missing: set[str] = {"effective_from (not published by this layer)"}
    invalid = False
    price_field_matches = 0

    for component in _PRICE_FIELDS:
        source = values[component]
        if not source:
            continue
        if _NEGATIVE_MONEY_RE.search(source):
            invalid = True
            continue
        first_match = _FIRST_HOUR_RE.search(source)
        increment_match = _INCREMENT_RE.search(source)
        if first_match or increment_match:
            if first_match is None or increment_match is None:
                missing.add("first-hour and subsequent-increment pair")
            else:
                first = _amount(first_match)
                increment = _amount(increment_match)
                if first is None or increment is None:
                    invalid = True
                else:
                    _append_rule(
                        rules,
                        {
                            "type": "first_hour_increment",
                            "first_hour_agorot": first,
                            "increment_minutes": 15,
                            "increment_agorot": increment,
                        },
                        component=component,
                        window_text=values.get(_WINDOW_FIELD.get(component, ""), ""),
                    )
                    price_field_matches += 1
                    missing.add("calendar window interpretation")

        for match in _FIXED_ENTRY_RE.finditer(source):
            amount = _amount(match)
            if amount is None:
                invalid = True
                continue
            validity = _VALID_HOURS_RE.search(source)
            rule: dict[str, Any] = {"type": "fixed_entry", "amount_agorot": amount}
            if validity:
                rule["valid_minutes"] = int(validity.group(1)) * 60
            else:
                missing.add("fixed-entry validity")
            _append_rule(
                rules,
                rule,
                component=component,
                window_text=values.get(_WINDOW_FIELD.get(component, ""), ""),
            )
            price_field_matches += 1

        hourly = _HOURLY_RE.search(source)
        if hourly:
            amount = _amount(hourly)
            if amount is None:
                invalid = True
            elif "בדקות בפועל" in source or "דקות בפועל" in source:
                _append_rule(
                    rules,
                    {"type": "hourly_actual_minutes", "hourly_agorot": amount},
                    component=component,
                    window_text=values.get(_WINDOW_FIELD.get(component, ""), ""),
                )
                price_field_matches += 1
                missing.add("calendar window interpretation")
            else:
                missing.add("explicit hourly billing increment")

        daily_max = _DAILY_MAX_RE.search(source)
        if daily_max:
            amount = _amount(daily_max)
            if amount is None:
                invalid = True
            else:
                _append_rule(
                    rules,
                    {"type": "daily_max", "amount_agorot": amount},
                    component=component,
                    window_text=values.get(_WINDOW_FIELD.get(component, ""), ""),
                )
                price_field_matches += 1

        if _MONEY_RE.search(source) and not any(
            rule.get("source_component") == component for rule in rules
        ):
            # Currency is present but the billing semantics were not recognized.
            missing.add("unrecognized billing semantics")

    notes = " ".join(values[key] for key in _ALL_FIELDS if values[key])
    free_matches = list(_FREE_STAY_RE.finditer(notes))
    free_minutes = next((int(match.group(1) or match.group(2)) for match in free_matches), None)
    if free_minutes is not None:
        rules.append({"type": "free_stay", "minutes": free_minutes})

    discounts: list[dict[str, Any]] = []
    for component in _ALL_FIELDS:
        text = values[component]
        for match in _RESIDENT_PERCENT_RE.finditer(text):
            percent = int(match.group(1) or match.group(2))
            if 0 < percent <= 100:
                discount = {
                    "type": "resident_discount",
                    "percent": percent,
                    "eligibility": "resident; profile eligibility must be checked",
                    "source_component": component,
                }
                if discount not in discounts:
                    discounts.append(discount)
    if discounts:
        missing.add("resident discount profile eligibility")

    if values["source_imported_at"]:
        # GIS import time is provenance, not a tariff effective date.
        missing.add("published effective date")
    if any(values[key] for key in ("tariff_monthly_day_text", "tariff_monthly_night_text")):
        missing.add("monthly-subscriber tariff semantics")
    if invalid:
        return NormalizedGISTariff("invalid", (), tuple(discounts), tuple(sorted(missing)))
    if price_field_matches == 0:
        explicit_free_components = [
            component
            for component in _PRICE_FIELDS
            if _EXPLICIT_FREE_RE.search(values[component])
            and not _FREE_STAY_RE.search(values[component])
            and not _MONEY_RE.search(values[component])
        ]
        if len(explicit_free_components) == 1:
            return NormalizedGISTariff(
                "parseable",
                ({"type": "free_parking", "source_components": explicit_free_components},),
                tuple(discounts),
                tuple(sorted(missing)),
                estimated_calculation_ready=True,
            )
        if has_price_text:
            return NormalizedGISTariff(
                "ambiguous",
                tuple(rules),
                tuple(discounts),
                tuple(sorted(missing | {"recognized pricing rule"})),
            )
        return NormalizedGISTariff(
            "missing",
            tuple(rules),
            tuple(discounts),
            tuple(sorted(missing | {"published pricing amount"})),
        )

    tariff_rules = [rule for rule in rules if rule.get("type") != "free_stay"]
    free_rules = [rule for rule in rules if rule.get("type") == "free_stay"]
    supported_types = {"first_hour_increment", "fixed_entry"}
    explicit_day_night = _has_explicit_day_night_pair(values, rules)
    bounded_day_entry = _has_bounded_day_and_entry_schedule(values, rules)
    if explicit_day_night or bounded_day_entry:
        missing.discard("calendar window interpretation")
        missing.discard("fixed-entry validity")
    estimated_ready = (
        explicit_day_night
        or bounded_day_entry
        or (
            len(tariff_rules) == 1
            and tariff_rules[0].get("type") in supported_types
            and len(free_rules) <= 1
            and not _has_calendar_window(tariff_rules[0])
            and (
                tariff_rules[0].get("type") != "fixed_entry"
                or isinstance(tariff_rules[0].get("valid_minutes"), int)
            )
        )
    )
    # Parse status describes source-text interpretation, not verification.
    if any("window interpretation" in item or "validity" in item for item in missing):
        status = "partial"
    else:
        status = "parseable"
    if not estimated_ready:
        missing.add("pricing-engine support for normalized GIS rules")
    return NormalizedGISTariff(
        status,
        tuple(rules),
        tuple(discounts),
        tuple(sorted(missing)),
        estimated_calculation_ready=estimated_ready,
    )


def gis_tariff_source_text(fields: Mapping[str, Any]) -> str:
    """Join all the price-related GIS fields (name and original text of each) into one text, to keep as
    evidence of where a tariff came from.
    """
    return "\n".join(
        f"{key}={_text(fields.get(key))}" for key in _ALL_FIELDS if _text(fields.get(key))
    )
