"""Enrich parking search results with walking ETA and price estimates."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from services.public_lots_service.services.navigation_provider import RoutesClient, walking_eta
from services.public_lots_service.services.pricing import Tariff, calculate_price
from services.public_lots_service.services.routes_client import (
    release_budget,
    reserve_budget,
    with_concurrency_limit,
)
from services.public_lots_service.services.tariff_registry import lookup as registry_lookup
from services.shared.schemas.enriched_result import (
    AvailabilityForecast,
    EnrichedLot,
    PriceEstimate,
    WalkingEstimate,
)
from services.shared.schemas.public_lot import LotOut

logger = logging.getLogger(__name__)

DEFAULT_PARKING_HOURS = 2


def _build_tariff(lot: LotOut) -> Tariff:
    entry = registry_lookup(lot.id)
    if entry:
        return Tariff(
            hourly_agorot=entry.rules.hourly_rate_agorot,
            daily_max_agorot=entry.rules.daily_max_agorot,
            verified=True,
            source=entry.source_description,
            currency="ILS",
            billing_unit="hour",
            billing_increment_minutes=entry.rules.billing_unit_minutes,
        )
    return Tariff(
        hourly_agorot=round(lot.tariff_day * 100) if lot.tariff_day is not None else None,
        daily_max_agorot=round(lot.tariff_daily * 100) if lot.tariff_daily is not None else None,
        verified=bool(lot.tariff_day_text or lot.tariff_day is not None),
        source="municipality_gis" if lot.tariff_day is not None else None,
        currency="ILS" if lot.tariff_day is not None else None,
        billing_unit="hour" if lot.tariff_day is not None else None,
        billing_increment_minutes=60 if lot.tariff_day is not None else None,
    )


def estimate_price(lot: LotOut, duration_minutes: int) -> PriceEstimate:
    tariff = _build_tariff(lot)
    calc = calculate_price(duration_minutes=duration_minutes, tariff=tariff)
    return PriceEstimate(
        total_agorot=calc.total_agorot,
        status=calc.status,
        tariff_source=tariff.source,
        reason=calc.reason,
    )


async def _safe_walking_eta(
    client: RoutesClient,
    lot: LotOut,
    destination: tuple[float, float],
    departure: datetime,
) -> WalkingEstimate | None:
    try:
        seconds, arrival = await walking_eta(client, (lot.lat, lot.lon), destination, departure)
        return WalkingEstimate(
            duration_seconds=seconds,
            walking_departure_at=departure,
            arrival_at=arrival,
            route_source="amazon_location_routes",
        )
    except Exception:
        logger.debug("Walking ETA failed for lot %s", lot.id, exc_info=True)
        return None


async def enrich_results(
    lots: list[LotOut],
    destination: tuple[float, float],
    departure: datetime,
    routes_client: RoutesClient | None = None,
    duration_minutes: int = DEFAULT_PARKING_HOURS * 60,
) -> list[EnrichedLot]:
    now = datetime.now(UTC)
    walking_departure = departure or now

    if routes_client and lots:
        try:
            reserve_budget(len(lots))
        except Exception:
            logger.info("Route budget exhausted; skipping walking ETA for %d lots", len(lots))
            walking_results: list[WalkingEstimate | None] = [None] * len(lots)
        else:
            failed_count = 0
            walking_tasks = [
                with_concurrency_limit(
                    _safe_walking_eta(routes_client, lot, destination, walking_departure)
                )
                for lot in lots
            ]
            walking_results = await asyncio.gather(*walking_tasks)
            failed_count = sum(1 for w in walking_results if w is None)
            if failed_count:
                release_budget(failed_count)
    else:
        walking_results = [None] * len(lots)

    enriched = []
    for lot, walking in zip(lots, walking_results, strict=False):
        price = estimate_price(lot, duration_minutes)
        forecast = _build_forecast(lot)
        enriched.append(EnrichedLot(lot=lot, walking=walking, price=price, forecast=forecast))
    return enriched


def _build_forecast(lot: LotOut) -> AvailabilityForecast | None:
    if lot.source == "forecast":
        return AvailabilityForecast(
            predicted_status=lot.status.value,
            availability_probability=None,
            data_confidence=lot.confidence if lot.confidence < 1.0 else None,
            reliability="medium" if lot.confidence >= 0.5 else "low",
            source="historical_pattern",
        )
    if lot.source == "live" and not lot.is_stale:
        return AvailabilityForecast(
            predicted_status=lot.status.value,
            availability_probability=None,
            data_confidence=lot.confidence,
            reliability="high",
            source="live_reading",
        )
    return None
