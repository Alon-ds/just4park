import asyncio
import hmac
from collections.abc import Awaitable
from dataclasses import replace
from datetime import UTC, datetime
from datetime import timedelta as _td

from fastapi import APIRouter, Depends, Header, Query
from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.prediction_service.diagnostics import readiness_by_horizon
from services.prediction_service.evaluation import evaluate_horizon_rows
from services.prediction_service.serving import PredictionRequest, predict_availability_batch
from services.prediction_service.shadow_ledger import (
    load_shadow_evaluation_rows,
    record_shadow_forecasts,
)
from services.public_lots_service.services import ranking, ranking_v2
from services.public_lots_service.services.geo_query import distance_m
from services.public_lots_service.services.gis_client import fetch_layer_970
from services.public_lots_service.services.ingestion import ingest_lots
from services.public_lots_service.services.occupancy_provider import (
    OccupancyReading,
    get_occupancies,
    get_occupancy,
)
from services.public_lots_service.services.pricing import billable_minutes, calculate_price
from services.public_lots_service.services.ranking_v2 import CandidateV2 as _CandidateV2
from services.public_lots_service.services.routing_policy import (
    ROUTES_BUDGET_EXHAUSTED,
    ROUTES_RATE_LIMITED,
    routing_policy,
)
from services.public_lots_service.services.tariff_registry import resolve_tariff
from services.shared.auth import UNAUTHENTICATED, get_current_user
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.errors import NOT_FOUND, VALIDATION, AppError
from services.shared.geo import bounding_box
from services.shared.models import LotStatus, PublicLot, User
from services.shared.models.user import DEFAULT_CITY
from services.shared.schemas.public_lot import LotOut, LotSearchResult
from services.shared.schemas.search import RankedOption
from services.shared.schemas.search_v2 import (
    ArrivalPredictionSchema,
    AvailabilityEvidenceSchema,
    AvailabilitySource,
    AvailabilityTier,
    CurrentOccupancySchema,
    JourneyLegSchema,
    ParkingKind,
    PriceEstimateSchema,
    PriceStatus,
    RankingExplanationSchema,
    RecommendedLotSchema,
    RouteStatus,
    SearchRequestV2,
    SearchResponseV2,
)

router = APIRouter(prefix="/v1/lots", tags=["lots"])

# Forecast-only lots have no snapshot age; sort them after any live reading on ties.
NO_FRESHNESS = 1e6


@router.get("/forecast-readiness")
async def forecast_readiness(
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Return sanitized per-horizon validation readiness without activating forecasts."""
    evaluation_rows = (
        await load_shadow_evaluation_rows(session)
        if settings.PREDICTION_SHADOW_LEDGER_ENABLED
        else []
    )
    evaluations: dict[int, dict[str, object]] = {}
    for item in evaluate_horizon_rows(evaluation_rows):
        horizon = item.get("model_horizon_minutes")
        if isinstance(horizon, int):
            evaluations[horizon] = item
    return {
        "mode": settings.PREDICTION_MODE,
        "shadow_ledger_enabled": settings.PREDICTION_SHADOW_LEDGER_ENABLED,
        "horizons": readiness_by_horizon({}, evaluations),
    }


@router.get("/forecast-evaluation")
async def forecast_evaluation(
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    """Return per-horizon scores for matured model-generated shadow outcomes."""
    if not settings.PREDICTION_SHADOW_LEDGER_ENABLED:
        return {"status": "disabled", "horizons": []}
    rows = await load_shadow_evaluation_rows(session)
    return {"status": "research_only", "horizons": evaluate_horizon_rows(rows)}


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


# ---------------------------------------------------------------------------
# Search V2 — unified smart recommendation endpoint
# ---------------------------------------------------------------------------

SHORTLIST_CAP = 10  # max candidates forwarded to routing/pricing


def _lot_status_to_tier(status: LotStatus) -> AvailabilityTier:
    return AvailabilityTier(status.value)


def _availability_source(source: str) -> AvailabilitySource:
    return (
        AvailabilitySource(source)
        if source in AvailabilitySource._value2member_map_
        else AvailabilitySource.none
    )


@router.post("/search/v2", response_model=SearchResponseV2)
async def search_v2(
    body: SearchRequestV2,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SearchResponseV2:
    now = datetime.now(UTC)
    departure = body.departure_at or now
    if body.exit_at is not None and body.exit_at <= now:
        raise AppError(VALIDATION, "exit_at must be in the future", 422)
    if body.exit_at is not None and body.arrival_at and body.exit_at <= body.arrival_at:
        raise AppError(VALIDATION, "exit_at must be after departure and arrival", 422)

    constraint_messages: list[str] = []
    degradation_messages: list[str] = []

    # INT-008: V2 covers public lots only; private marketplace is a separate service.
    if body.parking_kind == ParkingKind.private:
        degradation_messages.append(
            "V2 search covers public lots only; use the marketplace for private parking"
        )
        return SearchResponseV2(
            recommendations=[],
            total_candidates=0,
            shortlisted=0,
            routing_active=False,
            generated_at=now,
            constraint_messages=[],
            degradation_messages=degradation_messages,
        )

    # 1. Spatial candidates from PostgreSQL.
    min_lat, max_lat, min_lon, max_lon = bounding_box(
        body.destination.lat, body.destination.lon, body.radius_m
    )
    dist_expr = distance_m(body.destination.lat, body.destination.lon)
    rows = (
        await session.execute(
            select(PublicLot, dist_expr.label("distance_m")).where(
                PublicLot.city == body.city,
                PublicLot.lat.between(min_lat, max_lat),
                PublicLot.lon.between(min_lon, max_lon),
                dist_expr <= body.radius_m,
            )
        )
    ).all()
    total_candidates = len(rows)
    db_candidates = [(lot, float(d)) for lot, d in rows]

    # 2. Build candidates without pre-routing occupancy assumptions. Candidate
    # arrival timestamps are only known after each driving route is calculated.
    candidates: list[_CandidateV2] = []
    for lot, dist in db_candidates:
        candidates.append(
            _CandidateV2(
                lot_id=lot.id,
                status=LotStatus.UNKNOWN,
                confidence=0.0,
                is_stale=False,
                source="none",
                freshness_minutes=None,
                distance_m=dist,
            )
        )

    # 4. Hard constraints: remove closed lots before routing (saves AWS calls).
    constrained = ranking_v2.apply_hard_constraints(candidates, exclude_closed=True)
    for _, reason in constrained.removed:
        constraint_messages.append(reason)

    # 5. Shortlist by straight-line distance before AWS routing.
    shortlist = sorted(constrained.passed, key=lambda c: c.distance_m)[:SHORTLIST_CAP]
    lot_lookup: dict[str, PublicLot] = {lot.id: lot for lot, _ in db_candidates}

    # 6. Routing — per-lot driving and walking ETAs, limited by routing_policy.
    #    Routing happens BEFORE pricing so each lot's parking_arrival_at informs
    #    the candidate-specific price window (INT-013).
    routing_active = False
    routed: list[_CandidateV2] = list(shortlist)

    if body.routing_enabled and body.origin and settings.SEARCH_V2_ROUTING_ENABLED:
        routing_active = True
        origin = (body.origin.lat, body.origin.lon)
        destination = (body.destination.lat, body.destination.lon)

        async def _estimate(call: Awaitable[int], unavailable: str) -> int | None:
            # INT-016: any provider failure or policy refusal degrades, never crashes.
            try:
                return await call
            except AppError as exc:
                if exc.code in (ROUTES_RATE_LIMITED, ROUTES_BUDGET_EXHAUSTED):
                    degradation_messages.append(exc.message)
                else:
                    degradation_messages.append(unavailable)
                return None

        async def _route_lot(c: _CandidateV2) -> _CandidateV2:
            lot = lot_lookup[c.lot_id]
            drive_s, walk_s = await asyncio.gather(
                _estimate(
                    routing_policy.drive(user.id, origin, (lot.lat, lot.lon), departure),
                    f"driving ETA unavailable for lot {c.lot_id}",
                ),
                _estimate(
                    routing_policy.walk(user.id, (lot.lat, lot.lon), destination),
                    f"walking ETA unavailable for lot {c.lot_id}",
                ),
            )
            return replace(c, drive_seconds=drive_s, walk_seconds=walk_s)

        routed = list(await asyncio.gather(*[_route_lot(c) for c in shortlist]))

    elif body.routing_enabled and body.origin:
        degradation_messages.append("routing disabled by server policy")

    # Keep current occupancy distinct from candidate-specific future predictions.
    candidate_arrivals: dict[str, datetime | None] = {
        c.lot_id: body.arrival_at
        or (departure + _td(seconds=c.drive_seconds) if c.drive_seconds is not None else None)
        for c in routed
    }
    readings_by_lot = await get_occupancies(session, [c.lot_id for c in routed], now, now=now)
    predictions_by_lot = predict_availability_batch(
        [
            PredictionRequest(
                lot_id,
                now,
                target,
                current_status=readings_by_lot[lot_id].status.value,
                current_source=readings_by_lot[lot_id].source,
                current_observed_at=readings_by_lot[lot_id].observed_at,
                current_is_stale=readings_by_lot[lot_id].is_stale,
            )
            for lot_id, target in candidate_arrivals.items()
            if target is not None
        ]
    )
    if settings.PREDICTION_MODE == "shadow" and settings.PREDICTION_SHADOW_LEDGER_ENABLED:
        await record_shadow_forecasts(session, predictions_by_lot)
        await session.commit()

    routed = [
        replace(
            c,
            status=(
                readings_by_lot[c.lot_id].status
                if readings_by_lot[c.lot_id].source == "live"
                else LotStatus.UNKNOWN
            ),
            confidence=(
                readings_by_lot[c.lot_id].confidence
                if readings_by_lot[c.lot_id].source == "live"
                else 0.0
            ),
            is_stale=(
                readings_by_lot[c.lot_id].is_stale
                if readings_by_lot[c.lot_id].source == "live"
                else False
            ),
            source=(
                readings_by_lot[c.lot_id].source
                if readings_by_lot[c.lot_id].source == "live"
                else "none"
            ),
            freshness_minutes=(
                readings_by_lot[c.lot_id].freshness_minutes
                if readings_by_lot[c.lot_id].source == "live"
                else None
            ),
        )
        for c in routed
    ]

    # When an explicit parking arrival was not supplied, a fixed exit must be
    # after each candidate's route-derived arrival. Candidates without a usable
    # route cannot be checked against that exit and are omitted.
    if body.exit_at is not None and body.arrival_at is None:
        reachable = []
        for c in routed:
            candidate_arrival = candidate_arrivals[c.lot_id]
            if candidate_arrival is None:
                constraint_messages.append("route required to verify arrival before requested exit")
            elif candidate_arrival >= body.exit_at:
                constraint_messages.append("driver would arrive after the requested exit time")
            else:
                reachable.append(c)
        routed = reachable

    # Price the stay using the same verified tariff as a stand-alone price quote.
    priced: list[_CandidateV2] = []
    prices: dict[str, PriceEstimateSchema] = {}
    arrival_times: dict[str, datetime | None] = {}
    for c in routed:
        lot_arrival = candidate_arrivals[c.lot_id]
        arrival_times[c.lot_id] = lot_arrival

        lot_exit = body.exit_at
        if lot_exit is None and lot_arrival is not None and body.duration_minutes is not None:
            lot_exit = lot_arrival + _td(minutes=body.duration_minutes)
        if lot_arrival is None or lot_exit is None:
            price = PriceEstimateSchema(
                status=PriceStatus.unavailable,
                unavailable_reason="arrival time and parking duration are required",
            )
        else:
            tariff, _ = resolve_tariff(c.lot_id, lot_arrival, lot_exit)
            minutes = billable_minutes(lot_exit.astimezone(UTC) - lot_arrival.astimezone(UTC))
            calc = calculate_price(duration_minutes=minutes, tariff=tariff)
            price = PriceEstimateSchema(
                status=PriceStatus(calc.status),
                total_agorot=calc.total_agorot,
                billed_hours=calc.billed_hours if calc.status == "exact" else None,
                capped_by_daily_maximum=calc.capped_by_daily_maximum,
                unavailable_reason=calc.reason,
            )
        prices[c.lot_id] = price
        priced.append(
            replace(c, total_cost_agorot=price.total_agorot, cost_status=price.status.value)
        )

    # Keep the budget strict even when the driver asks to see unknown prices.
    unknown_prices: list[_CandidateV2] = []
    if body.max_total_agorot is not None:
        budget_result = ranking_v2.apply_hard_constraints(
            priced, max_total_agorot=body.max_total_agorot
        )
        for candidate, reason in budget_result.removed:
            constraint_messages.append(reason)
            if (
                body.include_unknown_price_alternatives
                and candidate.cost_status == PriceStatus.unavailable
                and candidate.status != LotStatus.CLOSED
            ):
                unknown_prices.append(candidate)
        priced = budget_result.passed

    def recommendation(sc: ranking_v2.ScoredCandidate) -> RecommendedLotSchema:
        c = sc.candidate
        lot = lot_lookup[c.lot_id]

        drive_arrival = arrival_times[c.lot_id]
        dest_arrival: datetime | None = None
        if drive_arrival is not None and c.walk_seconds is not None:
            dest_arrival = drive_arrival + _td(seconds=c.walk_seconds)

        current_occupancy = CurrentOccupancySchema(
            status=_lot_status_to_tier(c.status),
            source=_availability_source(c.source),
            observed_at=readings_by_lot[c.lot_id].observed_at if c.source == "live" else None,
            freshness_minutes=c.freshness_minutes,
            is_stale=c.is_stale,
            confidence=c.confidence,
        )
        arrival_forecast = ArrivalPredictionSchema(
            status=(
                "shadow"
                if settings.PREDICTION_MODE == "shadow"
                and predictions_by_lot.get(c.lot_id) is not None
                else predictions_by_lot[c.lot_id].status
                if c.lot_id in predictions_by_lot
                else "unavailable"
            ),
            target_arrival_at=(
                predictions_by_lot[c.lot_id].target_arrival_time
                if c.lot_id in predictions_by_lot
                else None
            ),
            horizon_minutes=(
                predictions_by_lot[c.lot_id].horizon_minutes
                if c.lot_id in predictions_by_lot
                else None
            ),
            issued_at=(
                predictions_by_lot[c.lot_id].issued_at if c.lot_id in predictions_by_lot else now
            ),
            model_horizon_minutes=(
                predictions_by_lot[c.lot_id].model_horizon_minutes
                if c.lot_id in predictions_by_lot
                else None
            ),
            probability_available=(
                None
                if settings.PREDICTION_MODE == "shadow"
                else predictions_by_lot[c.lot_id].probability_available
                if c.lot_id in predictions_by_lot
                else None
            ),
            model_version=(
                predictions_by_lot[c.lot_id].model_version
                if c.lot_id in predictions_by_lot
                else None
            ),
            source=(
                "shadow"
                if settings.PREDICTION_MODE == "shadow"
                else predictions_by_lot[c.lot_id].source
                if c.lot_id in predictions_by_lot
                else None
            ),
            limitations=(
                list(predictions_by_lot[c.lot_id].limitations)
                if c.lot_id in predictions_by_lot
                else []
            ),
            unavailable_reason=(
                "shadow estimates are not user-facing"
                if settings.PREDICTION_MODE == "shadow"
                else predictions_by_lot[c.lot_id].unavailable_reason
                if c.lot_id in predictions_by_lot
                else "candidate parking arrival is unknown"
            ),
            prediction_status=(
                "shadow"
                if settings.PREDICTION_MODE == "shadow"
                else predictions_by_lot[c.lot_id].status
                if c.lot_id in predictions_by_lot
                else "unavailable"
            ),
            validated_for_production=(
                settings.PREDICTION_MODE == "validated_real"
                and predictions_by_lot.get(c.lot_id) is not None
                and predictions_by_lot[c.lot_id].status == "validated_real"
            ),
            limitation=(
                "shadow estimates are not user-facing"
                if settings.PREDICTION_MODE == "shadow"
                else predictions_by_lot[c.lot_id].limitations[0]
                if c.lot_id in predictions_by_lot and predictions_by_lot[c.lot_id].limitations
                else predictions_by_lot[c.lot_id].unavailable_reason
                if c.lot_id in predictions_by_lot
                else "candidate parking arrival is unknown"
            ),
        )
        return RecommendedLotSchema(
            lot_id=lot.id,
            name=lot.name,
            lat=lot.lat,
            lon=lot.lon,
            address=lot.address,
            parking_arrival_at=drive_arrival,
            destination_arrival_at=dest_arrival,
            driving=JourneyLegSchema(
                duration_seconds=c.drive_seconds,
                status=RouteStatus.exact
                if c.drive_seconds is not None
                else RouteStatus.unavailable,
                provider=(settings.ROUTING_PROVIDER if c.drive_seconds is not None else None),
                computed_at=now if c.drive_seconds is not None else None,
                traffic_data_available=(
                    settings.ROUTING_PROVIDER == "amazon_location_routes_v2"
                    if c.drive_seconds is not None
                    else None
                ),
            ),
            walking=JourneyLegSchema(
                duration_seconds=c.walk_seconds,
                status=RouteStatus.exact if c.walk_seconds is not None else RouteStatus.unavailable,
                provider=(settings.ROUTING_PROVIDER if c.walk_seconds is not None else None),
                computed_at=now if c.walk_seconds is not None else None,
                traffic_data_available=False if c.walk_seconds is not None else None,
            ),
            price=prices[c.lot_id],
            availability=(
                AvailabilityEvidenceSchema(
                    tier=_lot_status_to_tier(c.status),
                    source=_availability_source(c.source),
                    observed_at=(
                        readings_by_lot[c.lot_id].observed_at if c.source == "live" else None
                    ),
                    is_stale=c.is_stale,
                    freshness_minutes=c.freshness_minutes,
                    confidence=c.confidence,
                )
            ),
            current_occupancy=current_occupancy,
            arrival_prediction=arrival_forecast,
            arrival_forecast=arrival_forecast,
            distance_m=c.distance_m,
            ranking=RankingExplanationSchema(
                score=sc.score,
                availability_score=sc.availability_score,
                price_score=sc.price_score,
                drive_score=sc.drive_score,
                walk_score=sc.walk_score,
                distance_score=sc.distance_score,
                reasons=sc.reasons,
                missing=sc.missing,
                limitations=sc.limitations,
            ),
        )

    return SearchResponseV2(
        recommendations=[
            recommendation(item) for item in ranking_v2.rank(priced, radius_m=body.radius_m)[:3]
        ],
        unknown_price_alternatives=[
            recommendation(item)
            for item in ranking_v2.rank(unknown_prices, radius_m=body.radius_m)[:3]
        ],
        total_candidates=total_candidates,
        shortlisted=len(shortlist),
        routing_active=routing_active,
        generated_at=now,
        constraint_messages=list(dict.fromkeys(constraint_messages)),
        degradation_messages=list(dict.fromkeys(degradation_messages)),
    )
