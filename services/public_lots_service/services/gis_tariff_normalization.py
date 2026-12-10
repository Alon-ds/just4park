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
_INCREMENT_RE = re.compile(
    r"כל\s*(?:¼|1/4|רבע)\s*שעה\s+נוספת\s+או\s+חלק\s+ממנה\s+" + _AMOUNT
)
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
_RESIDENT_PERCENT_RE = re.compile(
    r"הנחת\s+תושב(?:ים)?(?:\s+בסך)?\s*(\d{1,2})\s*%"
    r"|(?:(\d{1,2})\s*%\s*הנחה[^%]{0,40}תושב)"
)
_WINDOW_FIELD = {
    "tariff_day_text": "tariff_day_window",
    "tariff_night_text": "tariff_night_window",
    "tariff_daily_text": "tariff_daily_window",
}
_DAY_RANGE_RE = re.compile(
    r"(?:בימים|ימים)\s*([אבגדהוש])(?:[׳'`\"״])?\s*[-–־]\s*([אבגדהוש])"
)
_TIME_RANGE_RE = re.compile(
    r"(?P<start>\d{1,2}:\d{2})\s*(?:ועד|עד|[-–])\s*(?:(?:השעה|שעה)\s*)?(?P<end>\d{1,2}:\d{2})"
)
_DAY_NUMBERS = {"א": 6, "ב": 0, "ג": 1, "ד": 2, "ה": 3, "ו": 4, "ש": 5}


@dataclass(frozen=True)
class NormalizedGISTariff:
    """Parsed evidence; `parseable` does not mean price-calculation ready."""

    status: str
    rules: tuple[dict[str, Any], ...]
    discount_conditions: tuple[dict[str, Any], ...]
    missing_rules: tuple[str, ...]
    estimated_calculation_ready: bool = False


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _has_calendar_window(rule: Mapping[str, Any]) -> bool:
    texts = [rule.get("window_text", "")]
    windows = rule.get("window_texts", [])
    if isinstance(windows, list | tuple):
        texts.extend(windows)
    return any(isinstance(value, str) and any(char.isalnum() for char in value) for value in texts)


def _has_explicit_day_night_pair(
    values: Mapping[str, str], rules: list[dict[str, Any]]
) -> bool:
    """Recognize a same-field weekday hourly/fixed-entry schedule with full bounds."""
    hourly = [rule for rule in rules if rule.get("type") == "first_hour_increment"]
    fixed = [rule for rule in rules if rule.get("type") == "fixed_entry"]
    free = [rule for rule in rules if rule.get("type") == "free_stay"]
    if len(hourly) != 1 or len(fixed) != 1 or len(free) > 1 or len(rules) != 2 + len(free):
        return False
    hour_rule, fixed_rule = hourly[0], fixed[0]
    metadata = {"source_component", "source_components", "window_text", "window_texts"}
    component = hour_rule.get("source_components")
    if (
        not isinstance(component, list) or len(component) != 1
        or fixed_rule.get("source_components") != component
        or set(hour_rule) - metadata != {
            "type", "first_hour_agorot", "increment_minutes", "increment_agorot"
        }
        or set(fixed_rule) - metadata != {"type", "amount_agorot"}
    ):
        return False
    first = hour_rule.get("first_hour_agorot")
    increment = hour_rule.get("increment_minutes")
    increment_amount = hour_rule.get("increment_agorot")
    amount = fixed_rule.get("amount_agorot")
    if (
        any(not isinstance(value, int) or isinstance(value, bool) or value < 0
            for value in (first, increment_amount, amount))
        or not isinstance(increment, int) or isinstance(increment, bool)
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

    source = values.get(component[0], "")
    weekday_matches = list(_DAY_RANGE_RE.finditer(source))
    time_matches = list(_TIME_RANGE_RE.finditer(source))
    first_hour_text = _FIRST_HOUR_RE.search(source)
    fixed_text = _FIXED_ENTRY_RE.search(source)
    if (
        len(weekday_matches) != 1 or len(time_matches) != 2
        or first_hour_text is None or fixed_text is None
        or first_hour_text.start() < time_matches[0].end()
        or first_hour_text.start() >= time_matches[1].start()
        or fixed_text.start() < time_matches[1].end()
        or "למחרת" not in source[time_matches[1].start() : fixed_text.end() + 40]
    ):
        return False
    day_start, day_end = time_matches[0].group("start"), time_matches[0].group("end")
    night_start, night_end = time_matches[1].group("start"), time_matches[1].group("end")
    if night_start != day_end or night_end != day_start:
        return False
    days = weekday_matches[0].groups()
    cycle = (6, 0, 1, 2, 3, 4, 5)
    if any(day not in _DAY_NUMBERS for day in days):
        return False
    first_index, last_index = (cycle.index(_DAY_NUMBERS[day]) for day in days)
    return last_index >= first_index


def _agorot(value: str) -> int | None:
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
    return _agorot(match.group(group))


def _append_rule(
    rules: list[dict[str, Any]],
    rule: dict[str, Any],
    *,
    component: str,
    window_text: str,
) -> None:
    comparable = {
        key: value for key, value in rule.items()
        if key not in {"source_component", "window_text", "source_components", "window_texts"}
    }
    for existing in rules:
        existing_comparable = {
            key: value for key, value in existing.items()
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
    """Normalize explicit GIS fare patterns while keeping unknown semantics unknown.

    Supported source structures are first-hour plus quarter-hour increments,
    stated fixed-entry fees, and hourly actual-minute rates with an explicit
    daily cap. Day/night windows are retained verbatim and are not interpreted.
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
    free_minutes = next(
        (int(match.group(1) or match.group(2)) for match in free_matches), None
    )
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
        if has_price_text:
            return NormalizedGISTariff(
                "ambiguous", tuple(rules), tuple(discounts),
                tuple(sorted(missing | {"recognized pricing rule"})),
            )
        return NormalizedGISTariff(
            "missing", tuple(rules), tuple(discounts),
            tuple(sorted(missing | {"published pricing amount"})),
        )

    tariff_rules = [rule for rule in rules if rule.get("type") != "free_stay"]
    free_rules = [rule for rule in rules if rule.get("type") == "free_stay"]
    supported_types = {"first_hour_increment", "fixed_entry"}
    explicit_day_night = _has_explicit_day_night_pair(values, rules)
    if explicit_day_night:
        missing.discard("calendar window interpretation")
        missing.discard("fixed-entry validity")
    estimated_ready = explicit_day_night or (
        len(tariff_rules) == 1
        and tariff_rules[0].get("type") in supported_types
        and len(free_rules) <= 1
        and not _has_calendar_window(tariff_rules[0])
        and (
            tariff_rules[0].get("type") != "fixed_entry"
            or isinstance(tariff_rules[0].get("valid_minutes"), int)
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
    """Serialize all tariff-relevant GIS fields with field names and original text."""
    return "\n".join(
        f"{key}={_text(fields.get(key))}"
        for key in _ALL_FIELDS
        if _text(fields.get(key))
    )
