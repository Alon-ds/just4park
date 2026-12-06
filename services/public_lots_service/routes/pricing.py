from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.pricing import (
    billed_duration_minutes,
    calculate_price,
    tariff_for_lot,
)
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


JERUSALEM = ZoneInfo("Asia/Jerusalem")


@router.post("/quote", response_model=PriceQuoteSchema)
async def quote(
    request: PriceQuoteRequestSchema,
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PriceQuoteSchema:
    lot = await session.get(PublicLot, request.lot_or_listing_id)
    if lot is None:
        raise AppError(NOT_FOUND, "Parking lot not found", 404)

    local_arrival = request.arrival_at.astimezone(JERUSALEM)
    local_exit = request.exit_at.astimezone(JERUSALEM)
    tariff = tariff_for_lot(lot)
    calculation = calculate_price(
        duration_minutes=billed_duration_minutes(
            (request.exit_at - request.arrival_at).total_seconds()
        ),
        tariff=tariff,
        spans_midnight=local_arrival.date() != local_exit.date(),
    )
    spans_weekend = any(
        (local_arrival + timedelta(days=offset)).weekday() in (4, 5)
        for offset in range((local_exit.date() - local_arrival.date()).days + 1)
    )
    source = tariff.source if calculation.status == "exact" else "municipality_gis_unverified"
    line_items = (
        [
            PriceLineItemSchema(
                label="Parking tariff",
                amount_agorot=calculation.total_agorot,
            )
        ]
        if calculation.total_agorot is not None
        else []
    )
    return PriceQuoteSchema(
        id=str(uuid4()),
        lot_or_listing_id=lot.id,
        arrival_at=request.arrival_at,
        exit_at=request.exit_at,
        total_agorot=calculation.total_agorot,
        line_items=line_items,
        tariff_source=source or "municipality_gis_unverified",
        spans_midnight=local_arrival.date() != local_exit.date(),
        spans_weekend=spans_weekend,
        calculation_status=CalculationStatus(calculation.status),
        valid_until=datetime.now(UTC) + timedelta(minutes=5),
        unavailable_reason=calculation.reason,
    )
