from datetime import UTC, datetime

import pytest

from services.public_lots_service.services.enrichment import enrich_results, estimate_price
from services.shared.models import LotStatus
from services.shared.schemas.public_lot import LotOut


def _lot(lot_id: str = "test", tariff_day: float | None = 10.0) -> LotOut:
    return LotOut(
        id=lot_id,
        name=f"Lot {lot_id}",
        lat=32.08,
        lon=34.78,
        city="tel_aviv",
        status=LotStatus.AVAILABLE,
        source="live",
        confidence=1.0,
        tariff_day=tariff_day,
        tariff_day_text="10 NIS/hour" if tariff_day else None,
    )


class FakeRoutesClient:
    def __init__(self, duration: int = 600) -> None:
        self.duration = duration

    def calculate_routes(self, **kwargs: object) -> dict:
        return {"Routes": [{"Summary": {"Duration": self.duration}}]}


def test_estimate_price_with_gis_tariff() -> None:
    price = estimate_price(_lot(tariff_day=10.0), duration_minutes=120)
    assert price.status == "exact"
    assert price.total_agorot == 2000


def test_estimate_price_registry_lot() -> None:
    price = estimate_price(_lot(lot_id="LOT_1", tariff_day=6.0), duration_minutes=120)
    assert price.status == "exact"
    assert price.total_agorot == 1200


def test_estimate_price_no_tariff() -> None:
    price = estimate_price(_lot(tariff_day=None), duration_minutes=120)
    assert price.status == "unavailable"


@pytest.mark.asyncio
async def test_enrich_results_with_walking() -> None:
    lots = [_lot("a"), _lot("b")]
    client = FakeRoutesClient(duration=300)
    departure = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    enriched = await enrich_results(lots, (32.08, 34.78), departure, client, 120)
    assert len(enriched) == 2
    assert enriched[0].walking is not None
    assert enriched[0].walking.duration_seconds == 300
    assert enriched[0].price is not None


@pytest.mark.asyncio
async def test_enrich_results_without_client() -> None:
    lots = [_lot()]
    departure = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    enriched = await enrich_results(lots, (32.08, 34.78), departure, None, 120)
    assert len(enriched) == 1
    assert enriched[0].walking is None
    assert enriched[0].price is not None
