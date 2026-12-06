import hmac
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import boto3
from botocore.config import Config as BotoConfig
from fastapi import APIRouter, Depends, Header, Query
from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services import ranking
from services.public_lots_service.services.enrichment import enrich_results
from services.public_lots_service.services.geo_query import distance_m
from services.public_lots_service.services.gis_client import fetch_layer_970
from services.public_lots_service.services.ingestion import ingest_lots
from services.public_lots_service.services.occupancy_provider import (
    OccupancyReading,
    get_occupancies,
    get_occupancy,
)
from services.public_lots_service.services.pricing import Tariff, calculate_price
from services.public_lots_service.services.tariff_registry import lookup as registry_lookup
from services.shared.auth import UNAUTHENTICATED, get_current_user
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.errors import NOT_FOUND, AppError
from services.shared.geo import bounding_box
from services.shared.models import PublicLot, User
from services.shared.models.user import DEFAULT_CITY
from services.shared.schemas.enriched_result import EnrichedSearchResult
from services.shared.schemas.pricing_contract import (
    CalculationStatus,
    PriceLineItemSchema,
    PriceQuoteSchema,
)
from services.shared.schemas.public_lot import LotOut, LotSearchResult
from services.shared.schemas.search import RankedOption

router = APIRouter(prefix="/v1/lots", tags=["lots"])

# Forecast-only lots have no snapshot age; sort them after any live reading on ties.
NO_FRESHNESS = 1e6
JERUSALEM = ZoneInfo("Asia/Jerusalem")


def _lot_out(lot: PublicLot, reading: OccupancyReading) -> LotOut:
    return LotOut(
        id=lot.id,
        name=lot.name,
        lat=lot.lat,
        lon=lot.lon,
        city=lot.city,
        status=reading.status,
        source=reading.source,
        freshness_minutes=reading.freshness_minutes,
        observed_at=reading.observed_at,
        fetched_at=reading.fetched_at,
        is_stale=reading.is_stale,
        tariff_day=lot.tariff_day,
        tariff_night=lot.tariff_night,
        address=lot.address,
        capacity=lot.capacity,
        tariff_daily=lot.tariff_daily,
        tariff_notes=lot.tariff_notes,
        opening_hours=lot.opening_hours,
        tariff_day_text=lot.tariff_day_text,
        tariff_night_text=lot.tariff_night_text,
        tariff_daily_text=lot.tariff_daily_text,
        confidence=reading.confidence,
        free_spots=reading.free_spots if lot.cv_enabled else None,
    )


def require_internal_key(x_internal_key: str | None = Header(default=None)) -> None:
    """Service-to-service calls (GIS Lambda, cv-edge-service) carry the shared internal key."""
    expected = settings.INTERNAL_API_KEY
    if (
        not expected
        or not x_internal_key
        or not hmac.compare_digest(x_internal_key.encode(), expected.encode())
    ):
        raise AppError(UNAUTHENTICATED, "Invalid internal key", 401)


@router.post("/ingest", dependencies=[Depends(require_internal_key)])
async def ingest(session: AsyncSession = Depends(get_session)) -> dict[str, int]:
    raws = await fetch_layer_970()
    if not raws:
        # Fail loudly (the Lambda then fails and retries) instead of reporting a silent success.
        raise AppError("GIS_UNAVAILABLE", "GIS returned no parking lots", 502)
    return await ingest_lots(session, raws)


@router.get("/search", response_model=LotSearchResult)
async def search(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    radius_m: int = Query(default=1000, ge=1, le=5000),
    city: str = DEFAULT_CITY,
    at: AwareDatetime | None = Query(
        default=None, description="Arrival time; > 30 min ahead switches to the forecast"
    ),
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> LotSearchResult:
    now = datetime.now(UTC)
    arrival = at or now
    min_lat, max_lat, min_lon, max_lon = bounding_box(lat, lon, radius_m)
    distance_expr = distance_m(lat, lon)
    rows = (
        await session.execute(
            select(PublicLot, distance_expr.label("distance_m")).where(
                PublicLot.city == city,
                PublicLot.lat.between(min_lat, max_lat),
                PublicLot.lon.between(min_lon, max_lon),
                distance_expr <= radius_m,
            )
        )
    ).all()
    # Filter the exact circle in PostgreSQL rather than hydrating all box matches.
    candidates = [(lot, float(distance)) for lot, distance in rows]

    max_tariff = max(
        (lot.tariff_day for lot, _ in candidates if lot.tariff_day is not None), default=0.0
    )
    readings = await get_occupancies(session, [lot.id for lot, _ in candidates], arrival, now=now)
    outs: dict[str, LotOut] = {}
    options: list[RankedOption] = []
    for lot, distance in candidates:
        reading = readings[lot.id]
        option = RankedOption(
            availability=ranking.availability(reading.status, reading.confidence, reading.is_stale),
            price_norm=ranking.price_norm(lot.tariff_day, max_tariff),
            distance_norm=distance / radius_m,
            preference_fit=ranking.DEFAULT_PREFERENCE_FIT,
            freshness_minutes=(
                reading.freshness_minutes if reading.freshness_minutes is not None else NO_FRESHNESS
            ),
            distance_m=distance,
            lot_id=lot.id,
        )
        options.append(option)
        out = _lot_out(lot, reading)
        out.distance_m = round(distance, 1)
        out.score = ranking.score(option)
        outs[lot.id] = out
    return LotSearchResult(lots=[outs[o.lot_id] for o in ranking.rank(options)])


@router.get("/search/enriched", response_model=EnrichedSearchResult)
async def search_enriched(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    radius_m: int = Query(default=1000, ge=1, le=5000),
    duration_minutes: int = Query(default=120, ge=1, le=1440),
    city: str = DEFAULT_CITY,
    at: AwareDatetime | None = Query(
        default=None, description="Arrival time; > 30 min ahead switches to the forecast"
    ),
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> EnrichedSearchResult:
    """Search with walking ETA and price estimates per lot."""
    base = await search(lat, lon, radius_m, city, at, _user, session)
    try:
        routes_client = boto3.client(
            "geo-routes",
            region_name=settings.AWS_REGION,
            config=BotoConfig(connect_timeout=3, read_timeout=5, retries={"max_attempts": 1}),
        )
    except Exception:
        routes_client = None
    departure = at or datetime.now(UTC)
    enriched = await enrich_results(
        base.lots, (lat, lon), departure, routes_client, duration_minutes
    )
    return EnrichedSearchResult(results=enriched)


@router.get("/{lot_id}/price", response_model=PriceQuoteSchema)
async def quote_price(
    lot_id: str,
    arrival_at: AwareDatetime,
    exit_at: AwareDatetime,
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PriceQuoteSchema:
    lot = await session.get(PublicLot, lot_id)
    if lot is None:
        raise AppError(NOT_FOUND, "Lot not found", 404)

    duration_minutes = int((exit_at - arrival_at).total_seconds() // 60)
    registry_entry = registry_lookup(lot.id)
    if registry_entry:
        tariff = Tariff(
            hourly_agorot=registry_entry.rules.hourly_rate_agorot,
            daily_max_agorot=registry_entry.rules.daily_max_agorot,
            verified=True,
            source=registry_entry.source_description,
            currency="ILS",
            billing_unit="hour",
            billing_increment_minutes=registry_entry.rules.billing_unit_minutes,
        )
        tariff_source = registry_entry.source_description
    else:
        tariff = Tariff(
            hourly_agorot=round(lot.tariff_day * 100) if lot.tariff_day is not None else None,
            daily_max_agorot=(
                round(lot.tariff_daily * 100) if lot.tariff_daily is not None else None
            ),
            verified=bool(lot.tariff_day_text or lot.tariff_day is not None),
            source="municipality_gis" if lot.tariff_day is not None else None,
            currency="ILS" if lot.tariff_day is not None else None,
            billing_unit="hour" if lot.tariff_day is not None else None,
            billing_increment_minutes=60 if lot.tariff_day is not None else None,
        )
        tariff_source = "municipality_gis" if lot.tariff_day is not None else "none"
    calculation = calculate_price(duration_minutes=duration_minutes, tariff=tariff)
    local_arrival = arrival_at.astimezone(JERUSALEM)
    local_exit = exit_at.astimezone(JERUSALEM)
    line_items = []
    if calculation.total_agorot is not None:
        line_items.append(
            PriceLineItemSchema(
                label="verified hourly tariff", amount_agorot=calculation.total_agorot
            )
        )
    return PriceQuoteSchema(
        id=f"{lot.id}:{int(arrival_at.timestamp())}:{int(exit_at.timestamp())}",
        lot_or_listing_id=lot.id,
        arrival_at=arrival_at,
        exit_at=exit_at,
        total_agorot=calculation.total_agorot,
        line_items=line_items,
        tariff_source=tariff_source,
        spans_midnight=local_arrival.date() != local_exit.date(),
        spans_weekend=any(day.weekday() >= 5 for day in (local_arrival.date(), local_exit.date())),
        calculation_status=CalculationStatus(calculation.status),
        valid_until=datetime.now(UTC) + timedelta(minutes=5),
        unavailable_reason=calculation.reason,
    )


@router.get("/{lot_id}", response_model=LotOut)
async def get_lot(
    lot_id: str,
    at: AwareDatetime | None = Query(default=None),
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> LotOut:
    lot = await session.get(PublicLot, lot_id)
    if lot is None:
        raise AppError(NOT_FOUND, "Lot not found", 404)
    now = datetime.now(UTC)
    return _lot_out(lot, await get_occupancy(session, lot.id, at or now, now=now))
