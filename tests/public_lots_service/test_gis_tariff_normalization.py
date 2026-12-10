from services.public_lots_service.services.gis_tariff_normalization import (
    gis_tariff_source_text,
    normalize_gis_tariff,
)


def test_normalizes_gis_first_hour_increment_fixed_entry_and_discount_as_evidence() -> None:
    parsed = normalize_gis_tariff(
        {
            "tariff_day_text": (
                "ימים א`- ה` משעה 07:00 ועד השעה 16:00 לשעה ראשונה או חלק ממנה "
                "16 ₪, כל ¼ שעה נוספת או חלק ממנה 4 ₪, משעה 16:00 עד השעה 07:00 "
                "למחרת כניסה חד פעמית 24 ₪"
            ),
            "tariff_notes": (
                "השהייה בחניון עד 15 דקות ללא תשלום. בחניון זה ניתנת הנחת תושב בסך 75%."
            ),
        }
    )

    assert parsed.status == "parseable"
    assert parsed.estimated_calculation_ready is True
    assert {
        (rule["type"], rule.get("first_hour_agorot"), rule.get("increment_agorot"))
        for rule in parsed.rules
        if rule["type"] == "first_hour_increment"
    } == {("first_hour_increment", 1600, 400)}
    entry = next(rule for rule in parsed.rules if rule["type"] == "fixed_entry")
    assert entry["amount_agorot"] == 2400
    assert entry.get("valid_minutes") is None
    assert {r["type"] for r in parsed.rules} >= {"free_stay", "first_hour_increment", "fixed_entry"}
    assert parsed.rules[-1] == {"type": "free_stay", "minutes": 15}
    assert parsed.discount_conditions == (
        {
            "type": "resident_discount",
            "percent": 75,
            "eligibility": "resident; profile eligibility must be checked",
            "source_component": "tariff_notes",
        },
    )
    assert "fixed-entry validity" not in parsed.missing_rules
    assert "calendar window interpretation" not in parsed.missing_rules
    assert "effective_from (not published by this layer)" in parsed.missing_rules


def test_normalizes_actual_minute_hourly_rate_and_daily_maximum() -> None:
    parsed = normalize_gis_tariff(
        {
            "tariff_day_text": (
                "שעתי, 20 ₪ לשעה, החיוב לפי משך החניה בדקות בפועל, "
                "מקסימום ליום 52 ₪"
            ),
            "tariff_day_window": "בין השעות 07:00 בבוקר ועד 07:00 למחרת",
        }
    )

    assert parsed.status == "partial"
    assert {rule["type"] for rule in parsed.rules} == {"hourly_actual_minutes", "daily_max"}
    assert next(rule for rule in parsed.rules if rule["type"] == "hourly_actual_minutes")[
        "hourly_agorot"
    ] == 2000
    assert next(rule for rule in parsed.rules if rule["type"] == "daily_max")[
        "amount_agorot"
    ] == 5200
    assert "window_texts" in parsed.rules[0] or "window_texts" in parsed.rules[1]
    assert parsed.estimated_calculation_ready is False


def test_normalizes_fixed_entry_only_when_source_states_24_hour_validity() -> None:
    parsed = normalize_gis_tariff(
        {
            "tariff_day_text": "תעריף לכניסה חד פעמית 24 ₪, תקף ל-24 שעות מרגע כניסת הרכב",
            "tariff_notes": "השהייה בחניון עד 15 דקות ללא תשלום",
        }
    )
    entry = next(rule for rule in parsed.rules if rule["type"] == "fixed_entry")
    assert parsed.status == "parseable"
    assert entry["amount_agorot"] == 2400
    assert entry["valid_minutes"] == 1440
    assert {"type": "free_stay", "minutes": 15} in parsed.rules
    assert parsed.estimated_calculation_ready is True


def test_time_independent_quarter_hour_tariff_is_estimate_ready_without_effective_date() -> None:
    parsed = normalize_gis_tariff(
        {
            "tariff_day_text": (
                "ימים א`-ו`/שבת לשעה ראשונה או חלק ממנה 16 ₪, "
                "כל ¼ שעה נוספת או חלק ממנה 4 ₪"
            ),
            "tariff_notes": "השהייה בחניון עד 15 דקות ללא תשלום",
        }
    )
    assert parsed.estimated_calculation_ready is True
    assert parsed.rules[0]["type"] == "first_hour_increment"
    assert "effective_from (not published by this layer)" in parsed.missing_rules


def test_missing_or_conditional_free_text_never_becomes_a_zero_price() -> None:
    missing = normalize_gis_tariff({})
    conditional = normalize_gis_tariff(
        {"tariff_day_text": "ללא תשלום - יתכנו שינויים, בהתאם לשילוט במקום."}
    )
    assert missing.status == "missing" and missing.rules == ()
    assert conditional.status == "ambiguous" and conditional.rules == ()


def test_invalid_negative_amount_is_not_normalized() -> None:
    parsed = normalize_gis_tariff({"tariff_day_text": "תעריף שעתי -16 ₪ לשעה"})
    assert parsed.status == "invalid"
    assert parsed.rules == ()
    assert parsed.estimated_calculation_ready is False


def test_unknown_billing_semantics_remain_ambiguous_and_source_text_is_preserved() -> None:
    fields = {
        "tariff_day_text": "20 ₪",
        "tariff_day_window": "ימים א-ה 07:00-16:00",
        "source_imported_at": "",
    }
    parsed = normalize_gis_tariff(fields)
    source = gis_tariff_source_text(fields)
    assert parsed.status == "ambiguous"
    assert parsed.rules == ()
    assert "recognized pricing rule" in parsed.missing_rules
    assert "tariff_day_text=20 ₪" in source
    assert "effective_from" not in source


def test_duplicate_fixed_entry_text_merges_without_losing_source_windows() -> None:
    parsed = normalize_gis_tariff(
        {
            "tariff_night_text": "למחרת כניסה חד פעמית 24 ש\"ח",
            "tariff_night_window": (
                "תעריף לכניסה חד פעמית 24 ₪, תקף בימים א`- ה` "
                "בין השעות 22:00 עד 07:00 למחרת"
            ),
        }
    )
    entries = [rule for rule in parsed.rules if rule["type"] == "fixed_entry"]
    assert len(entries) == 1
    assert entries[0]["amount_agorot"] == 2400
    assert entries[0]["source_components"] == ["tariff_night_text", "tariff_night_window"]
    assert len(entries[0]["window_texts"]) == 1
