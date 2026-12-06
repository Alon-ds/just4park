from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.pricing import Tariff, calculate_price
from services.public_lots_service.services.tariff_registry import lookup as registry_lookup
from services.shared.auth import get_current_user
from services.shared.database import get_session
from services.shared.errors import NOT_FOUND, AppError
from services.shared.models import PublicLot, User
from services.shared.schemas.pricing_contract import (
    CalculationStatus,
    PriceLineItemSchema,
    PriceQuoteRequestSchema,
    PriceQuoteSchema,
)

router = APIRouter(prefix="/v1/pricing", tags=["pricing"])


def _agorot(value: float | None) -> int | None:
    return None if value is None else round(value * 100)


@router.post("/quote", response_model=PriceQuoteSchema)
async def quote(
    request: PriceQuoteRequestSchema,
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PriceQuoteSchema:
    lot = await session.get(PublicLot, request.lot_or_listing_id)
    if lot is None:
        raise AppError(NOT_FOUND, "Parking lot not found", 404)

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
        source = registry_entry.source_description
    else:
        tariff = Tariff(
            hourly_agorot=_agorot(lot.tariff_day),
            daily_max_agorot=_agorot(lot.tariff_daily),
            verified=bool(lot.tariff_day_text or lot.tariff_day is not None),
            source="municipality_gis" if lot.tariff_day is not None else None,
            currency="ILS" if lot.tariff_day is not None else None,
            billing_unit="hour" if lot.tariff_day is not None else None,
            billing_increment_minutes=60 if lot.tariff_day is not None else None,
        )
        source = lot.tariff_day_text or "municipality GIS tariff"
    calculation = calculate_price(
        duration_minutes=round((request.exit_at - request.arrival_at).total_seconds() / 60),
        tariff=tariff,
    )
    spans_weekend = any(
        (request.arrival_at + timedelta(days=offset)).weekday() >= 5
        for offset in range((request.exit_at.date() - request.arrival_at.date()).days + 1)
    )
    line_items = (
        [
            PriceLineItemSchema(
                label="Parking tariff",
                amount_agorot=calculation.total_agorot or 0,
            )
        ]
        if calculation.status == "exact"
        else []
    )
    return PriceQuoteSchema(
        id=str(uuid4()),
        lot_or_listing_id=lot.id,
        arrival_at=request.arrival_at,
        exit_at=request.exit_at,
        total_agorot=calculation.total_agorot or 0,
        line_items=line_items,
        tariff_source=source,
        spans_midnight=request.arrival_at.date() != request.exit_at.date(),
        spans_weekend=spans_weekend,
        calculation_status=CalculationStatus(calculation.status),
        valid_until=datetime.now(UTC) + timedelta(minutes=5),
    )
