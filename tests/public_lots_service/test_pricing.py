from datetime import datetime, timedelta
from typing import cast
from zoneinfo import ZoneInfo

import pytest

from services.public_lots_service.services.pricing import (
    PricingWindow,
    Tariff,
    billable_minutes,
    calculate_price,
)


def test_policy_v2_night_flat_and_hourly_duration_rules() -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    friday_evening = datetime(2026, 12, 11, 20, 20, tzinfo=ZoneInfo("Asia/Jerusalem"))
    night = Tariff(
        hourly_agorot=None,
        estimate_only=True,
        source="https://example.test/policy",
        currency="ILS",
        policy_rules={
            "night": {
                "kind": "flat_until_window_end",
                "amount_agorot": 3600,
                "window_start_local": "19:00",
                "window_end_local": "07:00",
            },
        },
        policy_schedule={"fri": [{"start": "19:00", "end": "24:00", "rule_id": "night"}]},
    )
    hourly = Tariff(
        hourly_agorot=None,
        estimate_only=True,
        source="https://example.test/policy",
        currency="ILS",
        policy_rules={"hourly": {"kind": "hourly_actual_minutes", "amount_agorot": 2400}},
        policy_schedule={"fri": [{"start": "00:00", "end": "24:00", "rule_id": "hourly"}]},
    )
    assert (
        calculate_price(duration_minutes=120, tariff=night, arrival_at=friday_evening).total_agorot
        == 3600
    )
    assert (
        calculate_price(duration_minutes=120, tariff=hourly, arrival_at=friday_evening).total_agorot
        == 4800
    )


@pytest.mark.parametrize(
    ("kind", "rule", "duration", "expected"),
    [
        (
            "first_hour_then_15min",
            {
                "kind": "first_hour_then_15min",
                "first_hour_agorot": 1600,
                "additional_15min_agorot": 400,
            },
            90,
            2400,
        ),
        ("rolling_24h_entry", {"kind": "rolling_24h_entry", "amount_agorot": 3000}, 1500, 6000),
        ("fixed_daily_entry", {"kind": "fixed_daily_entry", "amount_agorot": 4400}, 1500, 8800),
        (
            "flat_during_open_hours",
            {"kind": "flat_during_open_hours", "amount_agorot": 4900},
            1500,
            4900,
        ),
    ],
)
def test_policy_v2_supports_all_non_hourly_rule_types(
    kind: str, rule: dict[str, object], duration: int, expected: int
) -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    arrival = datetime(2026, 12, 11, 10, 0, tzinfo=ZoneInfo("Asia/Jerusalem"))
    tariff = Tariff(
        hourly_agorot=None,
        estimate_only=True,
        source="https://example.test/policy",
        currency="ILS",
        policy_rules={kind: rule},
        policy_schedule={"fri": [{"start": "00:00", "end": "24:00", "rule_id": kind}]},
    )
    result = calculate_price(duration_minutes=duration, tariff=tariff, arrival_at=arrival)
    assert result.status == "estimated"
    assert result.total_agorot == expected


def test_policy_v2_applies_hourly_daily_cap() -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    tariff = Tariff(
        hourly_agorot=None,
        estimate_only=True,
        source="https://example.test/policy",
        currency="ILS",
        policy_rules={
            "hourly": {
                "kind": "hourly_actual_minutes",
                "amount_agorot": 2000,
                "daily_cap_agorot": 5200,
            }
        },
        policy_schedule={"fri": [{"start": "00:00", "end": "24:00", "rule_id": "hourly"}]},
    )
    result = calculate_price(
        duration_minutes=360,
        tariff=tariff,
        arrival_at=datetime(2026, 12, 11, 10, 0, tzinfo=ZoneInfo("Asia/Jerusalem")),
    )
    assert result.total_agorot == 5200


# Minimal provenance required for an exact calculation.
VERIFIED = dict(
    verified=True,
    source="test-source",
    currency="ILS",
    billing_unit="hour",
    billing_increment_minutes=60,
)

TEL_AVIV = ZoneInfo("Asia/Jerusalem")
HAARAD_ESTIMATE = Tariff(
    hourly_agorot=None,
    source="https://www.ahuzot.co.il/parking/parkingdetails/?id=16",
    currency="ILS",
    billing_unit="hour",
    free_stay_minutes=15,
    estimate_only=True,
    pricing_windows=(
        PricingWindow((6, 0, 1, 2, 3), 7 * 60, 18 * 60, hourly_agorot=2400),
        PricingWindow((6, 0, 1, 2, 3), 18 * 60, 7 * 60, fixed_entry_agorot=3600, overnight=True),
    ),
    estimate_limitations=("Published operator information is non-binding.",),
)


# ---------------------------------------------------------------------------
# PRICE-005 — tariff provenance
# ---------------------------------------------------------------------------


def test_missing_hourly_tariff_is_unavailable_not_free() -> None:
    # With verified=False (default), provenance check fires before the hourly check.
    quote = calculate_price(duration_minutes=60, tariff=Tariff(hourly_agorot=None))

    assert quote.status == "unavailable"
    assert quote.total_agorot is None


def test_hourly_estimate_grid_quotes_exactly_one_hour_at_local_arrival_hour() -> None:
    tariff = Tariff(
        hourly_agorot=None,
        source="https://example.org/source",
        currency="ILS",
        estimate_only=True,
        hourly_estimates_by_hour=tuple([0] + [1200] * 23),
        estimate_limitations=("Estimated one-hour comparison only.",),
    )

    free_hour = calculate_price(
        duration_minutes=60,
        tariff=tariff,
        arrival_at=datetime(2026, 12, 9, 0, tzinfo=TEL_AVIV),
    )
    paid_hour = calculate_price(
        duration_minutes=60,
        tariff=tariff,
        arrival_at=datetime(2026, 12, 9, 1, tzinfo=TEL_AVIV),
    )

    assert (free_hour.status, free_hour.total_agorot) == ("estimated", 0)
    assert (paid_hour.status, paid_hour.total_agorot) == ("estimated", 1200)
    assert paid_hour.limitations == ("Estimated one-hour comparison only.",)


@pytest.mark.parametrize("duration_minutes", [15, 30, 59, 61, 120, 1440])
def test_hourly_estimate_grid_never_extrapolates_to_other_durations(duration_minutes: int) -> None:
    tariff = Tariff(
        hourly_agorot=None,
        source="https://example.org/source",
        currency="ILS",
        estimate_only=True,
        hourly_estimates_by_hour=(1200,) * 24,
    )

    quote = calculate_price(
        duration_minutes=duration_minutes,
        tariff=tariff,
        arrival_at=datetime(2026, 12, 9, 10, tzinfo=TEL_AVIV),
    )

    assert quote.status == "unavailable"
    assert quote.total_agorot is None


def test_missing_hourly_tariff_with_provenance_is_unavailable() -> None:
    # Even with full provenance, a None hourly rate is explicitly unavailable.
    quote = calculate_price(
        duration_minutes=60,
        tariff=Tariff(hourly_agorot=None, **VERIFIED),
    )

    assert quote.status == "unavailable"
    assert quote.reason == "hourly tariff is unavailable"


def test_unverified_tariff_cannot_produce_exact_price() -> None:
    quote = calculate_price(
        duration_minutes=60,
        tariff=Tariff(hourly_agorot=600, verified=False),
    )

    assert quote.status == "unavailable"
    assert quote.total_agorot is None
    assert quote.reason == "tariff provenance is not verified"


def test_default_tariff_is_unverified() -> None:
    # Tariff.verified defaults to False — constructing one without explicit
    # provenance fields must never produce an exact price.
    quote = calculate_price(duration_minutes=60, tariff=Tariff(hourly_agorot=600))

    assert quote.status == "unavailable"
    assert quote.reason == "tariff provenance is not verified"


def test_partial_provenance_is_still_unverified() -> None:
    # verified=True but missing billing fields → not exact.
    quote = calculate_price(
        duration_minutes=60,
        tariff=Tariff(hourly_agorot=600, verified=True, source="gis"),
    )

    assert quote.status == "unavailable"


@pytest.mark.parametrize(
    ("entry_hour", "exit_hour", "expected"), [(10, 12, 4800), (17, 19, 4800), (19, 21, 3600)]
)
def test_haarad_published_weekday_estimates_use_entry_window(
    entry_hour: int, exit_hour: int, expected: int
) -> None:
    arrival = datetime(2026, 12, 9, entry_hour, tzinfo=TEL_AVIV)
    quote = calculate_price(
        duration_minutes=(exit_hour - entry_hour) * 60,
        tariff=HAARAD_ESTIMATE,
        arrival_at=arrival,
    )
    assert quote.status == "estimated"
    assert quote.total_agorot == expected


def test_haarad_ten_minute_stay_is_free_without_deducting_grace_from_longer_stays() -> None:
    arrival = datetime(2026, 12, 9, 10, tzinfo=TEL_AVIV)
    free = calculate_price(duration_minutes=10, tariff=HAARAD_ESTIMATE, arrival_at=arrival)
    paid = calculate_price(duration_minutes=30, tariff=HAARAD_ESTIMATE, arrival_at=arrival)
    assert (free.status, free.total_agorot) == ("estimated", 0)
    assert (paid.status, paid.total_agorot) == ("estimated", 1200)


@pytest.mark.parametrize(("entry_hour", "expected"), [(7, 2400), (17, 2400), (18, 3600)])
def test_haarad_entry_time_boundaries(entry_hour: int, expected: int) -> None:
    arrival = datetime(2026, 12, 9, entry_hour, tzinfo=TEL_AVIV)
    quote = calculate_price(duration_minutes=60, tariff=HAARAD_ESTIMATE, arrival_at=arrival)
    assert quote.total_agorot == expected


def test_published_estimate_abstains_for_weekends_and_missing_source() -> None:
    saturday = datetime(2026, 12, 12, 10, tzinfo=TEL_AVIV)
    unsupported = calculate_price(duration_minutes=60, tariff=HAARAD_ESTIMATE, arrival_at=saturday)
    no_source = calculate_price(
        duration_minutes=120,
        arrival_at=datetime(2026, 12, 9, 10, tzinfo=TEL_AVIV),
        tariff=Tariff(
            hourly_agorot=None,
            currency="ILS",
            estimate_only=True,
            pricing_windows=HAARAD_ESTIMATE.pricing_windows,
        ),
    )
    assert unsupported.status == "unavailable"
    assert no_source.status == "unavailable"


def test_estimate_never_becomes_exact_or_verified() -> None:
    quote = calculate_price(
        duration_minutes=120,
        tariff=HAARAD_ESTIMATE,
        arrival_at=datetime(2026, 12, 9, 10, tzinfo=TEL_AVIV),
    )
    assert quote.status == "estimated"
    assert HAARAD_ESTIMATE.verified is False


# ---------------------------------------------------------------------------
# PRICE-010 — billing duration precision
# ---------------------------------------------------------------------------


def test_duration_rounds_up_to_a_billed_hour() -> None:
    quote = calculate_price(duration_minutes=61, tariff=Tariff(hourly_agorot=600, **VERIFIED))

    assert quote.status == "exact"
    assert quote.total_agorot == 1200
    assert quote.billed_hours == 2


def test_fifteen_minute_hourly_increment_prices_exactly_and_rounds_up() -> None:
    tariff = Tariff(
        hourly_agorot=2400,
        verified=True,
        source="synthetic-test-source",
        currency="ILS",
        billing_unit="hour",
        billing_increment_minutes=15,
    )

    one_minute = calculate_price(duration_minutes=1, tariff=tariff)
    fifteen_minutes = calculate_price(duration_minutes=15, tariff=tariff)
    sixteen_minutes = calculate_price(duration_minutes=16, tariff=tariff)

    assert one_minute.total_agorot == 600
    assert fifteen_minutes.total_agorot == 600
    assert sixteen_minutes.total_agorot == 1200


def test_exactly_one_hour_bills_one_hour() -> None:
    quote = calculate_price(duration_minutes=60, tariff=Tariff(hourly_agorot=600, **VERIFIED))

    assert quote.total_agorot == 600
    assert quote.billed_hours == 1


def test_one_minute_bills_one_hour() -> None:
    quote = calculate_price(duration_minutes=1, tariff=Tariff(hourly_agorot=600, **VERIFIED))

    assert quote.billed_hours == 1


def test_59_minutes_bills_one_hour() -> None:
    quote = calculate_price(duration_minutes=59, tariff=Tariff(hourly_agorot=600, **VERIFIED))

    assert quote.billed_hours == 1


def test_60_minutes_1_second_bills_two_hours() -> None:
    quote = calculate_price(
        duration_minutes=billable_minutes(timedelta(hours=1, seconds=1)),
        tariff=Tariff(hourly_agorot=600, **VERIFIED),
    )

    assert quote.billed_hours == 2
    assert quote.total_agorot == 1200


def test_zero_duration_is_rejected() -> None:
    quote = calculate_price(duration_minutes=0, tariff=Tariff(hourly_agorot=600, **VERIFIED))

    assert quote.status == "unavailable"
    assert quote.reason == "duration must be positive"


def test_negative_duration_is_rejected() -> None:
    quote = calculate_price(duration_minutes=-1, tariff=Tariff(hourly_agorot=600, **VERIFIED))

    assert quote.status == "unavailable"


def test_very_long_stay_bills_correctly() -> None:
    # 25 hours → 25 billed hours at 600 agorot each.
    quote = calculate_price(
        duration_minutes=25 * 60,
        tariff=Tariff(hourly_agorot=600, **VERIFIED),
    )

    assert quote.billed_hours == 25
    assert quote.total_agorot == 25 * 600


# ---------------------------------------------------------------------------
# PRICE-012 — daily maximum
# ---------------------------------------------------------------------------


def test_daily_maximum_caps_the_verified_hourly_total() -> None:
    quote = calculate_price(
        duration_minutes=8 * 60,
        tariff=Tariff(
            hourly_agorot=700, daily_max_agorot=3000, cap_policy="rolling_24_hours", **VERIFIED
        ),
    )

    assert quote.total_agorot == 3000
    assert quote.capped_by_daily_maximum is True


def test_stay_below_daily_max_is_not_capped() -> None:
    quote = calculate_price(
        duration_minutes=2 * 60,
        tariff=Tariff(
            hourly_agorot=700, daily_max_agorot=3000, cap_policy="rolling_24_hours", **VERIFIED
        ),
    )

    assert quote.total_agorot == 1400
    assert quote.capped_by_daily_maximum is False


def test_negative_daily_max_is_rejected() -> None:
    quote = calculate_price(
        duration_minutes=60,
        tariff=Tariff(hourly_agorot=600, daily_max_agorot=-1, **VERIFIED),
    )

    assert quote.status == "unavailable"
    assert quote.reason == "daily maximum is invalid"


# ---------------------------------------------------------------------------
# PRICE-011 — negative/zero tariff values
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("invalid_rate", [True, 1.5, float("nan"), float("inf")])
def test_non_integer_hourly_tariff_is_unavailable(invalid_rate: float | bool) -> None:
    quote = calculate_price(
        duration_minutes=60,
        tariff=Tariff(hourly_agorot=cast(int, invalid_rate), **VERIFIED),
    )
    assert quote.status == "unavailable"
    assert quote.total_agorot is None


@pytest.mark.parametrize("invalid_cap", [True, 1.5, float("nan"), float("inf")])
def test_non_integer_daily_cap_is_unavailable(invalid_cap: float | bool) -> None:
    quote = calculate_price(
        duration_minutes=60,
        tariff=Tariff(
            hourly_agorot=600,
            daily_max_agorot=cast(int, invalid_cap),
            cap_policy="entry",
            **VERIFIED,
        ),
    )
    assert quote.status == "unavailable"
    assert quote.total_agorot is None


def test_negative_hourly_tariff_is_unavailable() -> None:
    quote = calculate_price(
        duration_minutes=60,
        tariff=Tariff(hourly_agorot=-1, **VERIFIED),
    )

    assert quote.status == "unavailable"
    assert quote.reason == "hourly tariff is unavailable"


@pytest.mark.parametrize(
    ("hours", "total"), [(23, 3000), (24, 3000), (25, 3700), (48, 6000), (72, 9000)]
)
def test_verified_rolling_cap_applies_to_each_24_hour_period(hours: int, total: int) -> None:
    quote = calculate_price(
        duration_minutes=hours * 60,
        tariff=Tariff(
            hourly_agorot=700, daily_max_agorot=3000, cap_policy="rolling_24_hours", **VERIFIED
        ),
    )
    assert quote.status == "exact"
    assert quote.total_agorot == total


def test_verified_entry_cap_applies_once() -> None:
    quote = calculate_price(
        duration_minutes=48 * 60,
        tariff=Tariff(hourly_agorot=700, daily_max_agorot=3000, cap_policy="entry", **VERIFIED),
    )
    assert quote.total_agorot == 3000


@pytest.mark.parametrize("hours", [8, 24, 25, 48, 72])
def test_unknown_daily_cap_policy_cannot_produce_an_exact_price(hours: int) -> None:
    quote = calculate_price(
        duration_minutes=hours * 60,
        tariff=Tariff(hourly_agorot=700, daily_max_agorot=3000, **VERIFIED),
    )
    assert quote.status == "unavailable"
    assert quote.total_agorot is None


def test_fixed_entry_tariff_supports_explicit_grace_and_validity_window() -> None:
    entry_tariff = Tariff(
        hourly_agorot=None,
        verified=True,
        source="synthetic-test-source",
        currency="ILS",
        billing_unit="entry",
        entry_fee_agorot=3600,
        entry_valid_minutes=24 * 60,
        free_stay_minutes=15,
    )

    free = calculate_price(duration_minutes=15, tariff=entry_tariff)
    charged = calculate_price(duration_minutes=16, tariff=entry_tariff)
    full_window = calculate_price(duration_minutes=24 * 60, tariff=entry_tariff)
    beyond_window = calculate_price(duration_minutes=(24 * 60) + 1, tariff=entry_tariff)

    assert free.status == "exact" and free.total_agorot == 0
    assert charged.status == "exact" and charged.total_agorot == 3600
    assert full_window.status == "exact" and full_window.total_agorot == 3600
    assert beyond_window.status == "unavailable"
    assert beyond_window.reason == "stay exceeds the verified entry tariff window"


def test_fixed_entry_free_stay_cannot_exceed_the_tariff_validity_window() -> None:
    invalid_tariff = Tariff(
        hourly_agorot=None,
        verified=True,
        source="synthetic-test-source",
        currency="ILS",
        billing_unit="entry",
        entry_fee_agorot=3600,
        entry_valid_minutes=20,
        free_stay_minutes=30,
    )

    quote = calculate_price(duration_minutes=25, tariff=invalid_tariff)

    assert quote.status == "unavailable"
    assert quote.total_agorot is None
    assert quote.reason == "entry tariff is invalid"
