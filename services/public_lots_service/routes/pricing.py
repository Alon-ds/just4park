from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from services.public_lots_service.services.demo_lot import is_hidden
from services.public_lots_service.services.pricing import (
    applied_tariff_rules,
    billable_minutes,
    calculate_price,
)
from services.public_lots_service.services.tariff_registry import stay_dates
from services.public_lots_service.services.tariff_repository import resolve_tariff_for_stay
from services.shared.auth import get_current_user
from services.shared.database import get_session
from services.shared.errors import NOT_FOUND, AppError
from services.shared.models import PublicLot, User
from services.shared.schemas.pricing_contract import (
    CalculationStatus,
    PriceLineItemSchema,
    PriceQuoteRequestSchema,
    PriceQuoteSchema,
    TariffConfidence,
)

router = APIRouter(prefix="/v1/pricing", tags=["pricing"])


@router.post("/quote", response_model=PriceQuoteSchema)
async def quote(
    request: PriceQuoteRequestSchema,
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PriceQuoteSchema:
    """Price a stay at a public lot: find the tariff that applies to the arrival and exit times,
    calculate the price, and return it with the tariff source and how reliable it is. 404 for an
    unknown or hidden lot.
    """
    lot = await session.get(PublicLot, request.lot_or_listing_id)
    if lot is None or is_hidden(lot.id):
        raise AppError(NOT_FOUND, "Parking lot not found", 404)

    tariff, entry = await resolve_tariff_for_stay(
        session,
        lot.id,
        request.arrival_at,
        request.exit_at,
        tariff_version=request.tariff_version,
    )
    elapsed = request.exit_at.astimezone(UTC) - request.arrival_at.astimezone(UTC)
    minutes = billable_minutes(elapsed)
    calculation = calculate_price(
        duration_minutes=minutes,
        tariff=tariff,
        arrival_at=request.arrival_at,
    )
    requested_version_unavailable = request.tariff_version is not None and entry is None
    tariff_confidence = (
        TariffConfidence.verified
        if calculation.status == "exact" and entry is not None
        else TariffConfidence.published_estimate
        if calculation.status == "estimated" and entry is not None
        else TariffConfidence.partial
        if entry is not None
        else TariffConfidence.unknown
    )
    supported_total = (
        calculation.total_agorot
        if entry is not None
        and calculation.status in {"exact", "estimated"}
        and tariff_confidence in {TariffConfidence.verified, TariffConfidence.published_estimate}
        else None
    )
    first_day, last_day = stay_dates(request.arrival_at, request.exit_at)
    # Weekend in Tel Aviv includes Friday and Saturday.
    until_weekend = 0 if first_day.weekday() in {4, 5} else (4 - first_day.weekday()) % 7
    spans_weekend = (last_day - first_day).days >= until_weekend
    now = datetime.now(UTC)
    line_items = (
        [
            PriceLineItemSchema(
                label="Parking tariff",
                amount_agorot=calculation.total_agorot or 0,
            )
        ]
        if calculation.status == "exact" and tariff_confidence == TariffConfidence.verified
        else []
    )
    return PriceQuoteSchema(
        id=str(uuid4()),
        lot_or_listing_id=lot.id,
        arrival_at=request.arrival_at,
        exit_at=request.exit_at,
        total_agorot=supported_total,
        line_items=line_items,
        tariff_source=entry.source_name if entry else "No published tariff source",
        tariff_source_url=entry.source_url if entry else None,
        tariff_effective_from=entry.effective_from if entry else None,
        tariff_effective_until=entry.effective_until if entry else None,
        tariff_verified_at=entry.verified_at if entry else None,
        applied_tariff_rules=applied_tariff_rules(
            duration_minutes=minutes,
            tariff=tariff,
            calculation=calculation,
        ),
        limitations=(
            [*tariff.estimate_limitations, *calculation.limitations]
            if calculation.status == "estimated"
            else [
                "No user-specific discount is included.",
                "Tax treatment is not stated in the source.",
            ]
            if calculation.status == "exact"
            else [calculation.reason or "No supported tariff rule set is available."]
        ),
        duration_minutes=minutes,
        billing_policy=(
            "entry" if tariff.billing_unit == "entry" else tariff.cap_policy or "hourly"
        )
        if calculation.status in {"exact", "estimated"}
        else None,
        calculated_at=now,
        spans_midnight=first_day != last_day,
        spans_weekend=spans_weekend,
        calculation_status=CalculationStatus(calculation.status),
        tariff_confidence=tariff_confidence,
        tariff_observed_at=entry.collected_at if entry else None,
        valid_until=now + timedelta(minutes=5),
        unavailable_reason=(
            "requested tariff version is not the effective, unambiguous version for this stay"
            if requested_version_unavailable
            else calculation.reason
            if calculation.status == "unavailable"
            else None
        ),
    )
