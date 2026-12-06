from services.public_lots_service.routes import pricing as pricing_routes
from services.public_lots_service.services.pricing import (
    Tariff,
    billed_duration_minutes,
    calculate_price,
)
from tests.public_lots_service.conftest import CENTER, add_lot

VERIFIED = dict(
    verified=True,
    source="test-source",
    currency="ILS",
    billing_unit="hour",
    billing_increment_minutes=60,
)


def test_missing_hourly_tariff_is_unavailable_not_free() -> None:
    quote = calculate_price(duration_minutes=60, tariff=Tariff(hourly_agorot=None))

    assert quote.status == "unavailable"
    assert quote.total_agorot is None
    assert quote.reason == "hourly tariff is unavailable"


def test_duration_rounds_up_to_a_billed_hour() -> None:
    quote = calculate_price(duration_minutes=61, tariff=Tariff(hourly_agorot=600, **VERIFIED))

    assert quote.status == "exact"
    assert quote.total_agorot == 1200
    assert quote.billed_hours == 2


def test_partial_billing_minute_is_not_dropped() -> None:
    assert billed_duration_minutes(60 * 60 + 1) == 61


def test_daily_maximum_caps_the_verified_hourly_total() -> None:
    quote = calculate_price(
        duration_minutes=8 * 60,
        tariff=Tariff(hourly_agorot=700, daily_max_agorot=3000, **VERIFIED),
    )

    assert quote.total_agorot == 3000
    assert quote.capped_by_daily_maximum is True


def test_daily_maximum_does_not_apply_across_multiple_days() -> None:
    quote = calculate_price(
        duration_minutes=25 * 60,
        tariff=Tariff(hourly_agorot=700, daily_max_agorot=3000, **VERIFIED),
    )

    assert quote.status == "unavailable"
    assert quote.total_agorot is None


def test_daily_maximum_crossing_midnight_requires_explicit_rule() -> None:
    quote = calculate_price(
        duration_minutes=3 * 60,
        tariff=Tariff(hourly_agorot=700, daily_max_agorot=3000, **VERIFIED),
        spans_midnight=True,
    )

    assert quote.status == "unavailable"
    assert quote.total_agorot is None


def test_unverified_tariff_cannot_produce_exact_price() -> None:
    quote = calculate_price(
        duration_minutes=60,
        tariff=Tariff(hourly_agorot=600, verified=False),
    )

    assert quote.status == "unavailable"
    assert quote.total_agorot is None
    assert quote.reason == "tariff provenance is not verified"


def test_non_positive_duration_is_rejected() -> None:
    quote = calculate_price(duration_minutes=0, tariff=Tariff(hourly_agorot=600))

    assert quote.status == "unavailable"
    assert quote.reason == "duration must be positive"


def test_verified_zero_rate_is_genuinely_free() -> None:
    quote = calculate_price(duration_minutes=60, tariff=Tariff(hourly_agorot=0, **VERIFIED))

    assert quote.status == "exact"
    assert quote.total_agorot == 0


def test_non_finite_rates_are_unavailable() -> None:
    for rate in (float("nan"), float("inf"), float("-inf")):
        quote = calculate_price(duration_minutes=60, tariff=Tariff(hourly_agorot=rate, **VERIFIED))
        assert quote.status == "unavailable"
        assert quote.total_agorot is None


async def test_price_quote_requires_verified_tariff(authed_client, db_session) -> None:
    await add_lot(db_session, "priced", CENTER[0], CENTER[1], tariff_day=12.5)
    await db_session.commit()

    response = await authed_client.post(
        "/v1/pricing/quote",
        json={
            "lot_or_listing_id": "priced",
            "arrival_at": "2026-12-04T22:30:00+02:00",
            "exit_at": "2026-12-05T01:15:00+02:00",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_agorot"] is None
    assert body["calculation_status"] == "unavailable"
    assert body["spans_midnight"] is True
    assert body["spans_weekend"] is True
    assert body["tariff_source"] == "municipality_gis_unverified"


async def test_price_quote_preserves_verified_positive_price(
    authed_client, db_session, monkeypatch
) -> None:
    await add_lot(db_session, "priced-verified", CENTER[0], CENTER[1], tariff_day=12.5)
    await db_session.commit()
    monkeypatch.setattr(
        pricing_routes,
        "tariff_for_lot",
        lambda _lot: Tariff(hourly_agorot=1250, **VERIFIED),
    )

    response = await authed_client.post(
        "/v1/pricing/quote",
        json={
            "lot_or_listing_id": "priced-verified",
            "arrival_at": "2026-12-04T22:30:00+02:00",
            "exit_at": "2026-12-05T01:15:00+02:00",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_agorot"] == 3750
    assert body["calculation_status"] == "exact"
    assert body["line_items"][0]["amount_agorot"] == 3750
    assert body["tariff_source"] == "test-source"


async def test_price_quote_does_not_treat_missing_tariff_as_free(authed_client, db_session) -> None:
    await add_lot(db_session, "unknown-price", CENTER[0], CENTER[1], tariff_day=None)
    await db_session.commit()

    response = await authed_client.post(
        "/v1/pricing/quote",
        json={
            "lot_or_listing_id": "unknown-price",
            "arrival_at": "2026-12-02T10:00:00+02:00",
            "exit_at": "2026-12-02T11:00:00+02:00",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_agorot"] is None
    assert body["calculation_status"] == "unavailable"
    assert body["line_items"] == []
