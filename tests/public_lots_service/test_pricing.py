from services.public_lots_service.services.pricing import (
    Tariff,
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


def test_daily_maximum_caps_the_verified_hourly_total() -> None:
    quote = calculate_price(
        duration_minutes=8 * 60,
        tariff=Tariff(hourly_agorot=700, daily_max_agorot=3000, **VERIFIED),
    )

    assert quote.total_agorot == 3000
    assert quote.capped_by_daily_maximum is True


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


async def test_price_quote_uses_server_side_gis_tariff(authed_client, db_session) -> None:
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
    assert body["total_agorot"] == 3750
    assert body["calculation_status"] == "exact"
    assert body["spans_midnight"] is True
    assert body["spans_weekend"] is True
    assert body["tariff_source"] == "municipality GIS tariff"


async def test_registry_lot_returns_exact_price(authed_client, db_session) -> None:
    """LOT_1 is in the tariff registry — pricing should use registry rules."""
    await add_lot(db_session, "LOT_1", CENTER[0], CENTER[1], tariff_day=6.0)
    await db_session.commit()

    response = await authed_client.post(
        "/v1/pricing/quote",
        json={
            "lot_or_listing_id": "LOT_1",
            "arrival_at": "2026-12-02T10:00:00+02:00",
            "exit_at": "2026-12-02T12:00:00+02:00",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["calculation_status"] == "exact"
    assert body["total_agorot"] == 1200
    assert "rate sheet" in body["tariff_source"].lower()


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
    assert body["total_agorot"] == 0
    assert body["calculation_status"] == "unavailable"
    assert body["line_items"] == []
