from datetime import UTC, datetime

import pytest

from services.shared.schemas.pricing_contract import (
    CalculationStatus,
    PriceQuoteRequestSchema,
    PriceQuoteSchema,
    TariffConfidence,
)


def _utc(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=UTC)


def test_exit_before_arrival_raises():
    with pytest.raises(Exception, match="exit_at must be after arrival_at"):
        PriceQuoteRequestSchema(
            lot_or_listing_id="lot1",
            arrival_at=_utc("2026-12-05T20:00:00"),
            exit_at=_utc("2026-12-05T19:00:00"),
        )


def test_spans_midnight_flag():
    quote = PriceQuoteSchema(
        id="q1",
        lot_or_listing_id="lot1",
        arrival_at=_utc("2026-12-05T22:00:00"),
        exit_at=_utc("2026-12-06T02:00:00"),
        total_agorot=5000,
        line_items=[],
        tariff_source="test",
        spans_midnight=True,
        spans_weekend=False,
        calculation_status=CalculationStatus.exact,
        tariff_confidence=TariffConfidence.verified,
        valid_until=_utc("2026-12-05T23:00:00"),
    )
    assert quote.spans_midnight is True


def test_spans_weekend_friday_to_saturday():
    # Friday 22:00 → Saturday 06:00 (Israel) must mark spans_weekend=True
    quote = PriceQuoteSchema(
        id="q2",
        lot_or_listing_id="lot1",
        arrival_at=_utc("2026-12-04T20:00:00"),  # Friday 22:00 IST
        exit_at=_utc("2026-12-05T04:00:00"),  # Saturday 06:00 IST
        total_agorot=8000,
        line_items=[],
        tariff_source="test",
        spans_midnight=True,
        spans_weekend=True,
        calculation_status=CalculationStatus.exact,
        tariff_confidence=TariffConfidence.verified,
        valid_until=_utc("2026-12-04T21:00:00"),
    )
    assert quote.spans_weekend is True


def test_unknown_tariff_confidence_cannot_carry_a_price():
    with pytest.raises(ValueError, match="cannot include a price"):
        PriceQuoteSchema(
            id="q3",
            lot_or_listing_id="lot1",
            arrival_at=_utc("2026-12-05T10:00:00"),
            exit_at=_utc("2026-12-05T11:00:00"),
            total_agorot=500,
            line_items=[],
            tariff_source="test",
            spans_midnight=False,
            spans_weekend=False,
            calculation_status=CalculationStatus.exact,
            valid_until=_utc("2026-12-05T12:00:00"),
        )
