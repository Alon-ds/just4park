from datetime import UTC, datetime
from types import SimpleNamespace

from services.public_lots_service.services.gis_tariff_normalization import (
    gis_tariff_source_text,
    normalize_gis_tariff,
)
from services.public_lots_service.services.pricing import PricingWindow, Tariff, calculate_price
from services.public_lots_service.services.tariff_repository import _select_published_estimate


def test_policy_v2_record_beats_stale_gis_for_estimated_quote() -> None:
    from zoneinfo import ZoneInfo

    old_gis = make_record(
        source_name="GIS tariff review candidate",
        source_url="https://gisn.tel-aviv.gov.il/FeatureServer/0",
        operator_id=None,
        rules=[{"type": "free_parking"}],
    )
    old_gis.lot_id = "tlv_11"
    policy = make_record(
        source_name="Pricing policy v2 · תעריף חניון",
        source_url="https://www.ahuzot.co.il/Parking/",
        operator_id=None,
        rules=[
            {
                "type": "pricing_policy_v2",
                "policy_rules": {"night": {"kind": "flat_until_window_end", "amount_agorot": 3600}},
                "policy_schedule": {
                    "sun": [],
                    "mon": [],
                    "tue": [],
                    "wed": [],
                    "thu": [],
                    "fri": [{"start": "19:00", "end": "24:00", "rule_id": "night"}],
                    "sat": [],
                },
            }
        ],
    )
    policy.lot_id = "tlv_11"
    record, estimate = _select_published_estimate([old_gis, policy], "tlv_11")
    assert record is policy
    assert estimate is not None
    assert (
        calculate_price(
            duration_minutes=120,
            tariff=estimate,
            arrival_at=datetime(2026, 12, 11, 20, 20, tzinfo=ZoneInfo("Asia/Jerusalem")),
        ).total_agorot
        == 3600
    )


def test_owner_pango_policy_is_not_overridden_by_historical_gis_free() -> None:
    gis = make_record(
        source_name="GIS tariff review candidate",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[{"type": "free_parking"}],
    )
    gis.lot_id = "tlv_2007"
    gis.raw_source_text = "ללא תשלום בכפוף לשילוט"
    policy = make_record(
        source_name="Pricing policy v2 · פנגו",
        source_url="https://www.ahuzot.co.il/Parking/",
        operator_id=None,
        rules=[
            {
                "type": "pricing_policy_v2",
                "policy_rules": {
                    "pango": {
                        "kind": "hourly_actual_minutes",
                        "amount_agorot": 1240,
                        "origin": "product_pango_assumption",
                    }
                },
                "policy_schedule": {
                    day: [{"start": "00:00", "end": "24:00", "rule_id": "pango"}]
                    for day in ("sun", "mon", "tue", "wed", "thu", "fri", "sat")
                },
            }
        ],
    )
    policy.lot_id = "tlv_2007"
    record, estimate = _select_published_estimate([gis, policy], "tlv_2007")
    assert record is policy
    assert estimate is not None
    result = calculate_price(
        duration_minutes=60, tariff=estimate, arrival_at=datetime(2026, 12, 11, 20, 0, tzinfo=UTC)
    )
    assert (result.status, result.total_agorot) == ("estimated", 1240)


OPERATOR_RULES = [
    {
        "type": "hourly_window",
        "amount_agorot": 2400,
        "weekdays": [6, 0, 1, 2, 3],
        "start_local": "07:00",
        "end_local": "18:00",
        "billing": "actual_minutes",
        "continues_after_end": True,
    },
    {
        "type": "fixed_entry_window",
        "amount_agorot": 3600,
        "weekdays": [6, 0, 1, 2, 3],
        "start_local": "18:00",
        "end_local": "07:00",
        "overnight": True,
        "valid_until_local": "07:00",
    },
    {"type": "free_stay", "minutes": 15},
]


def make_record(*, source_name: str, source_url: str, operator_id: str | None, rules: list[dict]):
    return SimpleNamespace(
        lot_id="tlv_12",
        source_name=source_name,
        source_url=source_url,
        operator_id=operator_id,
        verification_status="unverified",
        version=1,
        collected_at=datetime(2026, 12, 9, tzinfo=UTC),
        rules=rules,
        raw_source_text="published tariff source text",
        effective_from=None,
        discount_conditions=[],
    )


def test_operator_estimate_retains_and_discloses_conflicting_gis_observation() -> None:
    operator = make_record(
        source_name="Ahuzot HaHof operator page",
        source_url="https://www.ahuzot.co.il/parking/parkingdetails/?id=16",
        operator_id="ahuzot_hahof",
        rules=OPERATOR_RULES,
    )
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[{"type": "gis_legacy_tariff", "amount_agorot": 1600}],
    )

    selected, estimate = _select_published_estimate([operator, gis], "tlv_12")

    assert selected is operator
    assert estimate is not None and estimate.estimate_only and not estimate.verified
    assert any("conflicting" in limitation.lower() for limitation in estimate.estimate_limitations)
    quote = calculate_price(
        duration_minutes=120,
        tariff=estimate,
        arrival_at=datetime.fromisoformat("2026-12-09T10:00:00+02:00"),
    )
    assert quote.status == "estimated"
    assert quote.total_agorot == 4800


def test_gis_record_alone_cannot_be_used_as_operator_published_estimate() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=OPERATOR_RULES,
    )
    selected, estimate = _select_published_estimate([gis], "tlv_12")
    assert selected is None
    assert estimate is None


def test_hourly_estimate_grid_is_a_labeled_one_hour_fallback() -> None:
    profile = make_record(
        source_name="Manual hourly estimate grid",
        source_url="https://gisn.tel-aviv.gov.il/GisOpenData/service.asmx/GetLayer?layerCode=970",
        operator_id=None,
        rules=[
            {
                "type": "hourly_estimate_grid",
                "currency": "ILS",
                "timezone": "Asia/Jerusalem",
                "duration_minutes": 60,
                "amounts_agorot_by_local_hour": [0] + [1800] * 23,
                "status": "estimated",
                "limitations": ["One-hour estimate only; do not extrapolate."],
            }
        ],
    )
    profile.raw_source_text = "derived estimate profile; original evidence retained"

    selected, estimate = _select_published_estimate([profile], "tlv_12")

    assert selected is profile and estimate is not None
    assert estimate.estimate_only and not estimate.verified
    free_hour = calculate_price(
        duration_minutes=60,
        tariff=estimate,
        arrival_at=datetime.fromisoformat("2026-12-09T00:00:00+02:00"),
    )
    assert (free_hour.status, free_hour.total_agorot) == ("estimated", 0)


def test_published_free_tariff_is_an_estimated_zero_with_signage_disclosure() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[{"type": "free_parking", "source_components": ["tariff_day_text"]}],
    )
    gis.raw_source_text = "tariff_day_text=ללא תשלום - יתכנו שינויים, בהתאם לשילוט במקום."
    _, estimate = _select_published_estimate([gis], "tlv_12")

    assert estimate is not None and estimate.published_free is True
    quote = calculate_price(
        duration_minutes=120,
        tariff=estimate,
        arrival_at=datetime.fromisoformat("2026-12-10T10:00:00+02:00"),
    )
    assert (quote.status, quote.total_agorot) == ("estimated", 0)


def test_laskov_stored_public_lot_tariff_supports_bounded_day_and_entry_windows() -> None:
    fields = {
        "tariff_day_text": (
            "ימים א-ה משעה 07:00 - 16:00 לשעה ראשונה או חלק ממנה 12 ₪, "
            "כל ¼ שעה נוספת או חלק ממנה 3 ₪, משעה 16:00 "
            'כניסה חד פעמית 20 ₪. ו-ש כניסה חד פעמית 20 ש"ח'
        ),
        "tariff_notes": "בחניון זה ניתנת הנחת תושב בסך 75% מתעריף החניון.",
    }
    parsed = normalize_gis_tariff(fields)
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=list(parsed.rules),
    )
    gis.lot_id = "tlv_29"
    gis.raw_source_text = gis_tariff_source_text(fields)

    selected, estimate = _select_published_estimate([gis], "tlv_29")
    assert selected is gis and estimate is not None
    examples = (
        ("2026-12-10T12:00:00+02:00", 60, 1200),
        ("2026-12-10T12:00:00+02:00", 120, 2400),
        ("2026-12-10T17:00:00+02:00", 120, 2000),
        ("2026-12-11T12:00:00+02:00", 120, 2000),
        ("2026-12-12T12:00:00+02:00", 120, 2000),
    )
    for timestamp, duration, total in examples:
        quote = calculate_price(
            duration_minutes=duration,
            tariff=estimate,
            arrival_at=datetime.fromisoformat(timestamp),
        )
        assert (quote.status, quote.total_agorot) == ("estimated", total)

    crossing_day = calculate_price(
        duration_minutes=120,
        tariff=estimate,
        arrival_at=datetime.fromisoformat("2026-12-10T23:00:00+02:00"),
    )
    assert (crossing_day.status, crossing_day.total_agorot) == ("unavailable", None)


def test_source_backed_gis_quarter_hour_tariff_estimates_all_requested_durations() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970",
        operator_id="ahuzot_hahof",
        rules=[
            {
                "type": "first_hour_increment",
                "first_hour_agorot": 1600,
                "increment_minutes": 15,
                "increment_agorot": 400,
                "source_components": ["tariff_day_text"],
            },
            {"type": "free_stay", "minutes": 15},
        ],
    )
    gis.raw_source_text = "tariff_day_text=16 NIS first hour, then 4 NIS per quarter hour"
    selected, estimate = _select_published_estimate([gis], "tlv_12")
    assert selected is gis and estimate is not None
    assert estimate.estimate_only is True and estimate.verified is False
    assert selected.effective_from is None

    arrival = datetime.fromisoformat("2026-12-09T10:00:00+02:00")
    expected = {
        10: 0,
        15: 0,
        16: 1600,
        30: 1600,
        60: 1600,
        61: 2000,
        75: 2000,
        90: 2400,
        120: 3200,
        180: 4800,
        360: 9600,
    }
    for minutes, total in expected.items():
        quote = calculate_price(duration_minutes=minutes, tariff=estimate, arrival_at=arrival)
        assert quote.status == "estimated"
        assert quote.total_agorot == total


def test_gis_fixed_entry_estimate_requires_explicit_validity_and_discloses_zero() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[
            {
                "type": "fixed_entry",
                "amount_agorot": 2400,
                "valid_minutes": 1440,
                "source_components": ["tariff_day_text"],
            },
            {"type": "free_stay", "minutes": 15},
        ],
    )
    gis.raw_source_text = "GIS tariff evidence"
    _, estimate = _select_published_estimate([gis], "tlv_12")
    assert estimate is not None
    arrival = datetime.fromisoformat("2026-12-09T10:00:00+02:00")
    zero = calculate_price(duration_minutes=15, tariff=estimate, arrival_at=arrival)
    assert (zero.status, zero.total_agorot) == ("estimated", 0)
    assert (
        calculate_price(duration_minutes=360, tariff=estimate, arrival_at=arrival).total_agorot
        == 2400
    )


def test_gis_separator_glyph_is_not_mistaken_for_an_unparsed_time_window() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[
            {
                "type": "fixed_entry",
                "amount_agorot": 2400,
                "valid_minutes": 1440,
                "window_texts": ["‡"],
                "source_components": ["tariff_day_text"],
            }
        ],
    )
    selected, estimate = _select_published_estimate([gis], "tlv_12")
    assert selected is gis and estimate is not None


def test_gis_estimate_rejects_window_without_calendar_support_and_bad_increment() -> None:
    url = "https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970"
    rules = [
        {
            "type": "first_hour_increment",
            "first_hour_agorot": 1600,
            "increment_minutes": 10,
            "increment_agorot": 200,
            "window_texts": ["weekdays 07:00-16:00"],
        }
    ]
    gis = make_record(
        source_name="Tel Aviv GIS layer 970", source_url=url, operator_id=None, rules=rules
    )
    gis.raw_source_text = "GIS tariff evidence"
    _, estimate = _select_published_estimate([gis], "tlv_12")
    assert estimate is None
    rules[0].pop("window_texts")
    rules[0]["increment_minutes"] = 0
    _, estimate = _select_published_estimate([gis], "tlv_12")
    assert estimate is None


def test_gis_day_and_evening_tariff_uses_only_explicit_window_semantics() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[
            {
                "type": "first_hour_increment",
                "first_hour_agorot": 1600,
                "increment_minutes": 15,
                "increment_agorot": 400,
                "source_components": ["tariff_day_text"],
            },
            {
                "type": "fixed_entry",
                "amount_agorot": 2400,
                "source_components": ["tariff_day_text"],
            },
            {"type": "free_stay", "minutes": 15},
        ],
    )
    gis.raw_source_text = (
        "tariff_day_text=ימים א`- ה` משעה 07:00 ועד השעה 16:00 "
        "לשעה ראשונה או חלק ממנה 16 ₪, כל ¼ שעה נוספת או חלק ממנה 4 ₪, "
        "משעה 16:00 עד השעה 07:00 למחרת כניסה חד פעמית 24 ₪\n"
        "tariff_notes=רכב הנכנס לפי מחירון שעתי החל מ07:00 ישלם לפי תעריף שעתי ביציאה"
    )
    _, estimate = _select_published_estimate([gis], "tlv_12")
    assert estimate is not None and estimate.estimate_only and not estimate.verified

    tz = "2026-12-10T"
    day = datetime.fromisoformat(tz + "10:00:00+02:00")
    day_two_hours = calculate_price(duration_minutes=120, tariff=estimate, arrival_at=day)
    day_three_hours = calculate_price(duration_minutes=180, tariff=estimate, arrival_at=day)
    assert (day_two_hours.status, day_two_hours.total_agorot) == ("estimated", 3200)
    assert (day_three_hours.status, day_three_hours.total_agorot) == ("estimated", 4800)

    evening = datetime.fromisoformat(tz + "19:00:00+02:00")
    evening_quote = calculate_price(duration_minutes=120, tariff=estimate, arrival_at=evening)
    assert (evening_quote.status, evening_quote.total_agorot) == ("estimated", 2400)
    crossing = datetime.fromisoformat(tz + "15:00:00+02:00")
    crossing_quote = calculate_price(duration_minutes=120, tariff=estimate, arrival_at=crossing)
    assert (crossing_quote.status, crossing_quote.total_agorot) == ("estimated", 3200)


def test_nordau_published_schedule_covers_weekday_day_night_and_free_stay() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[
            {
                "type": "first_hour_increment",
                "first_hour_agorot": 1600,
                "increment_minutes": 15,
                "increment_agorot": 400,
                "source_components": ["tariff_day_text"],
            },
            {
                "type": "fixed_entry",
                "amount_agorot": 2400,
                "source_components": ["tariff_night_text"],
            },
            {"type": "free_stay", "minutes": 15},
        ],
    )
    gis.lot_id = "tlv_11"
    gis.raw_source_text = (
        "gis_external_id=11\n"
        "tariff_day_text=שעתי בימים א` - ה` ‡ מהשעה 07:00 עד 19:00 ‡ "
        "שעתי בימי ו` ‡ מהשעה 07:00 עד 16:00 ‡ לשעה ראשונה או חלק ממנה 16 ₪ ‡ "
        "כל ¼ שעה נוספת או חלק ממנה 4 ₪\n"
        "tariff_night_text=חד פעמי 24 ₪ ‡ בימים א` - ה` ‡ מהשעה 19:00 עד 07:00 ‡ "
        "בימי ו' ‡ מהשעה 16:00 עד 07:00 ‡ בימי ש' וחגים ‡ מהשעה 07:00 עד 07:00\n"
        "tariff_notes=השהייה בחניון עד 15 דקות ללא תשלום"
    )

    _, estimate = _select_published_estimate([gis], "tlv_11")
    assert estimate is not None
    day = datetime.fromisoformat("2026-12-10T12:00:00+02:00")
    evening = datetime.fromisoformat("2026-12-10T19:19:00+02:00")
    free = calculate_price(duration_minutes=15, tariff=estimate, arrival_at=day)
    day_quote = calculate_price(duration_minutes=120, tariff=estimate, arrival_at=day)
    evening_quote = calculate_price(duration_minutes=120, tariff=estimate, arrival_at=evening)
    friday_evening = datetime.fromisoformat("2026-12-11T16:00:00+02:00")
    saturday = datetime.fromisoformat("2026-12-12T08:00:00+02:00")
    friday_quote = calculate_price(duration_minutes=120, tariff=estimate, arrival_at=friday_evening)
    saturday_quote = calculate_price(duration_minutes=360, tariff=estimate, arrival_at=saturday)
    day_crossing = calculate_price(
        duration_minutes=120, tariff=estimate, arrival_at=day.replace(hour=18)
    )
    boundary_cases = (
        ("05:00", 2400),
        ("06:00", 2400),
        ("07:00", 3200),
        ("17:00", 3200),
        ("18:00", 3200),
        ("19:00", 2400),
    )
    assert (free.status, free.total_agorot) == ("estimated", 0)
    assert (day_quote.status, day_quote.total_agorot) == ("estimated", 3200)
    assert (evening_quote.status, evening_quote.total_agorot) == ("estimated", 2400)
    assert (friday_quote.status, friday_quote.total_agorot) == ("estimated", 2400)
    assert (saturday_quote.status, saturday_quote.total_agorot) == ("estimated", 2400)
    assert (day_crossing.status, day_crossing.total_agorot) == ("estimated", 3200)
    for time, expected in boundary_cases:
        quote = calculate_price(
            duration_minutes=120,
            tariff=estimate,
            arrival_at=datetime.fromisoformat(f"2026-12-10T{time}:00+02:00"),
        )
        assert (quote.status, quote.total_agorot) == ("estimated", expected)
        assert quote.total_agorot is not None
    for time in ("06:00", "18:00"):
        quote = calculate_price(
            duration_minutes=120,
            tariff=estimate,
            arrival_at=datetime.fromisoformat(f"2026-12-10T{time}:00+02:00"),
        )
        assert any("Assumed the tariff applicable at entry" in item for item in quote.limitations)


def test_gis_day_night_tariff_estimates_unspecified_cross_window_behavior() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[
            {
                "type": "first_hour_increment",
                "first_hour_agorot": 1600,
                "increment_minutes": 15,
                "increment_agorot": 400,
                "source_components": ["tariff_day_text"],
            },
            {
                "type": "fixed_entry",
                "amount_agorot": 2400,
                "source_components": ["tariff_day_text"],
            },
        ],
    )
    gis.raw_source_text = (
        "tariff_day_text=ימים א`- ה` משעה 07:00 ועד השעה 16:00 "
        "לשעה ראשונה או חלק ממנה 16 ₪, כל ¼ שעה נוספת או חלק ממנה 4 ₪, "
        "משעה 16:00 עד השעה 07:00 למחרת כניסה חד פעמית 24 ₪"
    )
    _, estimate = _select_published_estimate([gis], "tlv_12")
    assert estimate is not None
    arrival = datetime.fromisoformat("2026-12-10T15:00:00+02:00")
    quote = calculate_price(duration_minutes=120, tariff=estimate, arrival_at=arrival)
    assert (quote.status, quote.total_agorot) == ("estimated", 3200)
    assert quote.limitations and "day/night billing transition" in quote.limitations[0]


def test_explicit_source_stay_validity_limit_is_not_overridden() -> None:
    estimate = Tariff(
        hourly_agorot=None,
        source="https://example.org/tariffs",
        currency="ILS",
        estimate_only=True,
        pricing_windows=(
            PricingWindow((3,), 7 * 60, 19 * 60, hourly_agorot=1600, continues_after_end=False),
            PricingWindow(
                (3,),
                19 * 60,
                7 * 60,
                fixed_entry_agorot=2400,
                overnight=True,
                stay_valid_until_window_end=True,
            ),
        ),
    )
    quote = calculate_price(
        duration_minutes=120,
        tariff=estimate,
        arrival_at=datetime.fromisoformat("2026-12-10T06:00:00+02:00"),
    )
    assert (quote.status, quote.total_agorot) == ("unavailable", None)


def test_explicit_entry_rate_continuation_precedes_fallback_assumption() -> None:
    estimate = Tariff(
        hourly_agorot=None,
        source="https://example.org/tariffs",
        currency="ILS",
        estimate_only=True,
        pricing_windows=(
            PricingWindow((3,), 7 * 60, 19 * 60, hourly_agorot=1600, continues_after_end=True),
            PricingWindow((3,), 19 * 60, 7 * 60, fixed_entry_agorot=2400, overnight=True),
        ),
    )
    quote = calculate_price(
        duration_minutes=120,
        tariff=estimate,
        arrival_at=datetime.fromisoformat("2026-12-10T18:00:00+02:00"),
    )
    assert (quote.status, quote.total_agorot) == ("estimated", 3200)
    assert not quote.limitations


def test_entry_time_fallback_covers_overnight_exit_into_next_tariff_period() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[
            {
                "type": "first_hour_increment",
                "first_hour_agorot": 1600,
                "increment_minutes": 15,
                "increment_agorot": 400,
                "source_components": ["tariff_day_text"],
            },
            {
                "type": "fixed_entry",
                "amount_agorot": 2400,
                "source_components": ["tariff_night_text"],
            },
            {"type": "free_stay", "minutes": 0},
        ],
    )
    gis.lot_id = "tlv_11"
    gis.raw_source_text = (
        "tariff_day_text=שעתי בימים א` - ה` מהשעה 07:00 עד 19:00, "
        "שעתי בימי ו` מהשעה 07:00 עד 16:00 "
        "לשעה ראשונה או חלק ממנה 16 ₪, כל ¼ שעה נוספת או חלק ממנה 4 ₪\n"
        "tariff_night_text=חד פעמי 24 ₪ בימים א` - ה` מהשעה 19:00 עד 07:00 "
        "ובימי ו` מהשעה 16:00 עד 07:00, ובימי ש` וחגים מהשעה 07:00 עד 07:00"
    )
    _, estimate = _select_published_estimate([gis], "tlv_11")
    assert estimate is not None

    overnight = calculate_price(
        duration_minutes=9 * 60,
        tariff=estimate,
        arrival_at=datetime.fromisoformat("2026-12-10T23:00:00+02:00"),
    )
    assert (overnight.status, overnight.total_agorot) == ("estimated", 2400)
    assert any("Assumed the tariff applicable at entry" in item for item in overnight.limitations)


def test_entry_time_fallback_does_not_fill_a_missing_boundary_tariff_amount() -> None:
    estimate = Tariff(
        hourly_agorot=None,
        source="https://example.org/tariffs",
        currency="ILS",
        estimate_only=True,
        pricing_windows=(
            PricingWindow((3,), 7 * 60, 19 * 60, hourly_agorot=1600, continues_after_end=False),
            PricingWindow((3,), 19 * 60, 7 * 60, overnight=True),
        ),
    )
    quote = calculate_price(
        duration_minutes=30,
        tariff=estimate,
        arrival_at=datetime.fromisoformat("2026-12-10T18:45:00+02:00"),
    )
    assert (quote.status, quote.total_agorot) == ("unavailable", None)


def test_gis_estimate_combines_separate_day_and_night_source_fields() -> None:
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=[
            {
                "type": "first_hour_increment",
                "first_hour_agorot": 1600,
                "increment_minutes": 15,
                "increment_agorot": 400,
                "source_components": ["tariff_day_text"],
            },
            {
                "type": "fixed_entry",
                "amount_agorot": 2400,
                "source_components": ["tariff_night_text", "tariff_night_window"],
            },
            {"type": "free_stay", "minutes": 15},
        ],
    )
    gis.raw_source_text = (
        "tariff_day_text=שעתי תקף בימים א` - ה` ‡ בין השעות 07:00 בבוקר עד 22:00 ‡ "
        "לשעה ראשונה או חלק ממנה 16 ₪ ‡ כל ¼ שעה נוספת או חלק ממנה 4 ₪ ‡\n"
        "tariff_day_window=רכב הנכנס לפי תעריף שעתי החל מ-07:00 ישלם לפי תעריף שעתי ביציאה\n"
        'tariff_night_text=למחרת כניסה חד פעמית 24 ש"ח\n'
        "tariff_night_window=תעריף לכניסה חד פעמית 24 ₪ ‡ תקף בימים א` - ה` "
        "בין השעות 22:00 עד 07:00 בבוקר שלמחרת ובימי שישי, שבת\n"
        "tariff_notes=השהייה בחניון עד 15 דקות ללא תשלום. הנחת תושב 75%."
    )
    gis.lot_id = "tlv_42"
    _, estimate = _select_published_estimate([gis], "tlv_42")
    assert estimate is not None

    reference_windows = (
        ("12:00", 60, 1600),
        ("12:00", 120, 3200),
        ("18:56", 120, 3200),
        ("21:00", 120, 3200),
        ("23:00", 120, 2400),
    )
    for time, duration, expected_agorot in reference_windows:
        arrival = datetime.fromisoformat(f"2026-12-10T{time}:00+02:00")
        quote = calculate_price(duration_minutes=duration, tariff=estimate, arrival_at=arrival)
        assert (quote.status, quote.total_agorot) == ("estimated", expected_agorot)
    for timestamp in (
        "2026-12-11T12:00:00+02:00",
        "2026-12-12T12:00:00+02:00",
    ):
        weekend_quote = calculate_price(
            duration_minutes=120,
            tariff=estimate,
            arrival_at=datetime.fromisoformat(timestamp),
        )
        assert (weekend_quote.status, weekend_quote.total_agorot) == ("estimated", 2400)


def test_sapir_source_backed_free_estimate_is_zero_with_signage_disclosure() -> None:
    fields = {"tariff_day_text": "ללא תשלום - יתכנו שינויים, בהתאם לשילוט במקום."}
    parsed = normalize_gis_tariff(fields)
    gis = make_record(
        source_name="Tel Aviv GIS layer 970",
        source_url="https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970",
        operator_id=None,
        rules=list(parsed.rules),
    )
    gis.lot_id = "tlv_2007"
    gis.raw_source_text = gis_tariff_source_text(fields)

    _, estimate = _select_published_estimate([gis], "tlv_2007")
    assert estimate is not None and estimate.published_free is True
    quote = calculate_price(
        duration_minutes=120,
        tariff=estimate,
        arrival_at=datetime.fromisoformat("2026-12-10T19:19:00+02:00"),
    )
    assert (quote.status, quote.total_agorot) == ("estimated", 0)
    assert any("signage" in limitation.lower() for limitation in estimate.estimate_limitations)
