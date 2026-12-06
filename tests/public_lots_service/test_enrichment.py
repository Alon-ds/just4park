from datetime import UTC, datetime

import pytest

from services.public_lots_service.services.enrichment import enrich_results, estimate_price
from services.shared.models import LotStatus
from services.shared.schemas.public_lot import LotOut


def _lot(
    lot_id: str = "test",
    tariff_day: float | None = 10.0,
    lat: float = 32.08,
    lon: float = 34.78,
) -> LotOut:
    return LotOut(
        id=lot_id,
        name=f"Lot {lot_id}",
        lat=lat,
        lon=lon,
        city="tel_aviv",
        status=LotStatus.AVAILABLE,
        source="live",
        confidence=1.0,
        tariff_day=tariff_day,
        tariff_day_text="10 NIS/hour" if tariff_day else None,
    )


class FakeRoutesClient:
    """Records all requests and returns a fixed duration."""

    def __init__(self, duration: int = 600) -> None:
        self.duration = duration
        self.requests: list[dict] = []

    def calculate_routes(self, **kwargs: object) -> dict:
        self.requests.append(kwargs)
        return {"Routes": [{"Summary": {"Duration": self.duration}}]}


class AsymmetricRoutesClient:
    """Returns different durations based on origin latitude to detect reversed coordinates."""

    def __init__(self) -> None:
        self.requests: list[dict] = []

    def calculate_routes(self, **kwargs: object) -> dict:
        self.requests.append(kwargs)
        origin_lon_lat = kwargs["Origin"]
        if origin_lon_lat[1] > 32.09:
            return {"Routes": [{"Summary": {"Duration": 999}}]}
        return {"Routes": [{"Summary": {"Duration": 300}}]}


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
    assert enriched[0].walking.route_source == "amazon_location_routes"
    assert enriched[0].walking.walking_departure_at == departure
    assert enriched[0].price is not None


@pytest.mark.asyncio
async def test_enrich_results_without_client() -> None:
    lots = [_lot()]
    departure = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    enriched = await enrich_results(lots, (32.08, 34.78), departure, None, 120)
    assert len(enriched) == 1
    assert enriched[0].walking is None
    assert enriched[0].price is not None


@pytest.mark.asyncio
async def test_walking_direction_is_lot_to_destination() -> None:
    """Walking route must go FROM the parking lot TO the user's destination."""
    lot = _lot("a", lat=32.10, lon=34.79)
    destination = (32.07, 34.77)
    client = FakeRoutesClient(duration=480)
    departure = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    await enrich_results([lot], destination, departure, client, 120)
    assert len(client.requests) == 1
    req = client.requests[0]
    assert req["Origin"] == [34.79, 32.10], "Walking origin must be the lot coordinates"
    assert req["Destination"] == [34.77, 32.07], "Walking dest must be the user destination"
    assert req["TravelMode"] == "Pedestrian"


@pytest.mark.asyncio
async def test_reversed_coordinates_produce_different_duration() -> None:
    """Asymmetric mock proves the route is not accidentally reversed."""
    lot = _lot("a", lat=32.10, lon=34.79)
    destination = (32.07, 34.77)
    client = AsymmetricRoutesClient()
    departure = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    enriched = await enrich_results([lot], destination, departure, client, 120)
    assert enriched[0].walking is not None
    assert enriched[0].walking.duration_seconds == 999, (
        "Duration 999 means origin lat > 32.09 (the lot), proving lot-to-destination direction"
    )


@pytest.mark.asyncio
async def test_walking_failure_returns_none() -> None:
    """A route provider failure should not crash the enrichment."""

    class FailingClient:
        def calculate_routes(self, **kwargs: object) -> dict:
            raise RuntimeError("provider down")

    lot = _lot("a")
    departure = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    enriched = await enrich_results([lot], (32.07, 34.77), departure, FailingClient(), 120)
    assert enriched[0].walking is None
    assert enriched[0].price is not None
