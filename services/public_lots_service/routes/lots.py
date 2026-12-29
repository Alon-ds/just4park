"""Public parking routes: GIS ingestion, lot details, price quotes and the ranked search.

Endpoints (prefix /v1/lots):
    POST /ingest            Pull the municipal GIS layer and store the lots (internal key).
    GET  /search            Legacy search by radius.
    POST /search/v2         Ranked recommendations (the main search).
    GET  /{lot_id}          One lot with its occupancy.
    GET  /{lot_id}/price    Price quote for a stay.

Search v2 pipeline (see `_search_v2_execute`):
    1. Find nearby public lots in PostgreSQL and collapse duplicate lot identities.
    2. Read their current occupancy and build the candidates.
    3. Remove closed lots, then keep a shortlist of at most 10 by straight-line distance.
    4. Get driving and walking times through the routing policy (limited and budgeted).
    5. Request an availability forecast for each candidate's own arrival time.
    6. Use a forecast probability only when the release gate allows it; otherwise use the
       labelled fallbacks (history, estimate) and never present them as live data.
    7. Price each stay with the same tariff resolver as a stand-alone quote.
    8. Apply the budget and walking limits, rank, and return the top 3 recommendations
       (the demo lot may be added after them).

Missing routing, forecast or price data lowers the result's detail and adds a message;
it does not fail the search. This module orchestrates the steps; ranking, routing, forecast
and pricing live in their own modules.
"""

import asyncio
import hashlib
import json
import logging
import time
import uuid
from collections.abc import Awaitable
from dataclasses import replace
from datetime import UTC, datetime
from datetime import timedelta as _td
from typing import Annotated, TypeVar, cast

from fastapi import APIRouter, Depends, Header, Query
from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.prediction_service.serving import PredictionRequest, predict_availability_batch
from services.public_lots_service.routes.pricing import quote as price_quote
from services.public_lots_service.services import ranking, ranking_v2
from services.public_lots_service.services.canonical_identity import collapse_candidate_rows
from services.public_lots_service.services.demo_lot import (
    DEMO_LOT,
    is_hidden,
    top_with_demo,
    visible_lots,
)
from services.public_lots_service.services.geo_query import distance_m
from services.public_lots_service.services.gis_client import fetch_layer_970
from services.public_lots_service.services.historical_s3_reader import (
    get_historical_evidence,
    get_synthetic_evidence,
)
from services.public_lots_service.services.ingestion import ingest_lots
from services.public_lots_service.services.occupancy_provider import (
    STALE_AFTER,
    OccupancyReading,
    get_occupancies,
    get_occupancy,
)
from services.public_lots_service.services.pricing import (
    applied_tariff_rules,
    billable_minutes,
    calculate_price,
)
from services.public_lots_service.services.ranking_v2 import CandidateV2 as _CandidateV2
from services.public_lots_service.services.routing_policy import (
    ROUTES_BUDGET_EXHAUSTED,
    ROUTES_RATE_LIMITED,
    routing_policy,
)
from services.public_lots_service.services.search_metrics import search_metrics
from services.public_lots_service.services.search_singleflight import SearchReplay
from services.public_lots_service.services.smart_fallback import choose_fallback
from services.public_lots_service.services.tariff_repository import resolve_tariffs_for_stays
from services.shared.auth import get_current_user, require_internal_key
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.errors import NOT_FOUND, VALIDATION, AppError
from services.shared.geo import bounding_box
from services.shared.models import LotStatus, PublicLot, User
from services.shared.models.s3_archive import GISArchiveOutbox
from services.shared.models.user import DEFAULT_CITY
from services.shared.schemas.pricing_contract import (
    PriceQuoteRequestSchema,
    PriceQuoteSchema,
    TariffConfidence,
)
from services.shared.schemas.public_lot import LotOut, LotSearchResult
from services.shared.schemas.search import RankedOption
from services.shared.schemas.search_v2 import (
    ArrivalPredictionSchema,
    AvailabilityEvidenceSchema,
    AvailabilitySource,
    AvailabilityTier,
    CoordV2,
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


def _canonical_city(value: str) -> str:
    """Normalize user-facing Tel Aviv aliases to the stored PublicLot key."""
    normalized = value.strip().casefold().replace("-", " ").replace("_", " ")
    if normalized in {"tel aviv", "tel aviv yafo", "תל אביב", "תל אביב יפו"}:
        return DEFAULT_CITY
    return value


logger = logging.getLogger(__name__)
_RouteValue = TypeVar("_RouteValue")
search_replay = SearchReplay(
    ttl_seconds=settings.SEARCH_V2_REPLAY_TTL_SECONDS,
    max_entries=settings.SEARCH_V2_REPLAY_MAX_ENTRIES,
)
# Forecast-only lots have no snapshot age; sort them after any live reading on ties.
NO_FRESHNESS = 1e6


def _lot_out(lot: PublicLot, reading: OccupancyReading) -> LotOut:
    """Build the API response for a lot from the lot record and its current occupancy reading."""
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
        is_demo=lot.id == DEMO_LOT.id,
    )


@router.post("/ingest", dependencies=[Depends(require_internal_key)])
async def ingest(
    session: AsyncSession = Depends(get_session),
    x_collection_cycle_id: Annotated[uuid.UUID | None, Header()] = None,
    x_scheduled_at: Annotated[AwareDatetime | None, Header()] = None,
) -> dict[str, int]:
    """Internal endpoint called by the GIS poller: fetch the municipal parking layer (970), store the
    lots and their current status, and (with S3 archiving on) record the archive cycle. A retry with
    the same cycle id returns the stored result. Returns the counts of lots, snapshots and forecast
    bins; 502 if the municipality returns no lots.
    """
    if not settings.GIS_LOCAL_INGEST_ENABLED:
        raise AppError("GIS_INGEST_DISABLED", "Local GIS ingestion is disabled", 503)
    started = time.perf_counter()
    cycle_id = x_collection_cycle_id
    if settings.S3_ARCHIVE_ENABLED and cycle_id is None:
        cycle_id = uuid.uuid4()
    scheduled_at = x_scheduled_at or datetime.now(UTC)

    if settings.S3_ARCHIVE_ENABLED and cycle_id is not None:
        existing_cycle = await session.scalar(
            select(GISArchiveOutbox).where(GISArchiveOutbox.collection_cycle_id == cycle_id)
        )
        if existing_cycle is not None:
            logger.info(
                "GIS cycle retry reused committed outbox cycle_id=%s scheduled_at=%s fetched_at=%s",
                cycle_id,
                existing_cycle.scheduled_at.isoformat(),
                existing_cycle.fetched_at.isoformat(),
            )
            return {
                "lots_upserted": existing_cycle.record_count,
                "snapshots_created": existing_cycle.snapshot_count,
                "forecast_bins": int(
                    cast(int, existing_cycle.payload.get("forecast_bin_count", 0))
                ),
            }

    gis_started = time.perf_counter()
    raws = await fetch_layer_970()
    gis_ms = round((time.perf_counter() - gis_started) * 1000, 2)
    if not raws:
        # Fail loudly (the Lambda then fails and retries) instead of reporting a silent success.
        raise AppError("GIS_UNAVAILABLE", "GIS returned no parking lots", 502)
    fetched_at = datetime.now(UTC)
    result = await ingest_lots(
        session,
        raws,
        now=fetched_at,
        collection_cycle_id=cycle_id,
        scheduled_at=scheduled_at,
    )
    logger.info(
        "GIS ingestion committed cycle_id=%s scheduled_at=%s fetched_at=%s lots=%d snapshots=%d "
        "forecast_bins=%d gis_fetch_ms=%.2f request_ms=%.2f",
        cycle_id,
        scheduled_at.isoformat(),
        fetched_at.isoformat(),
        result["lots_upserted"],
        result["snapshots_created"],
        result["forecast_bins"],
        gis_ms,
        (time.perf_counter() - started) * 1000,
    )
    return result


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
    """Legacy lot search: lots within `radius_m` of a point, nearest first, each with its occupancy
    at the arrival time (a forecast when the arrival is more than 30 minutes ahead).
    """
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
                visible_lots(),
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


@router.get("/{lot_id}/price", response_model=PriceQuoteSchema)
async def quote_price(
    lot_id: str,
    arrival_at: AwareDatetime,
    exit_at: AwareDatetime,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PriceQuoteSchema:
    """Price of parking at a lot between an arrival and an exit time. The exit must be after the
    arrival.
    """
    if exit_at.astimezone(UTC) <= arrival_at.astimezone(UTC):
        raise AppError(VALIDATION, "exit_at must be after arrival_at", 422)
    request = PriceQuoteRequestSchema(
        lot_or_listing_id=lot_id, arrival_at=arrival_at, exit_at=exit_at
    )
    return await price_quote(request, user, session)


@router.get("/{lot_id}", response_model=LotOut)
async def get_lot(
    lot_id: str,
    at: AwareDatetime | None = Query(default=None),
    _user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> LotOut:
    """Return one lot with its occupancy at the given time (default now); 404 if it does not exist
    or is hidden.
    """
    lot = await session.get(PublicLot, lot_id)
    if lot is None or is_hidden(lot.id):
        raise AppError(NOT_FOUND, "Lot not found", 404)
    now = datetime.now(UTC)
    return _lot_out(lot, await get_occupancy(session, lot.id, at or now, now=now))


# ---------------------------------------------------------------------------
# Search V2 — unified smart recommendation endpoint
# ---------------------------------------------------------------------------

SHORTLIST_CAP = 10  # max candidates forwarded to routing/pricing


def _lot_status_to_tier(status: LotStatus) -> AvailabilityTier:
    """Convert a lot status to the matching availability tier of the v2 API."""
    return AvailabilityTier(status.value)


def _availability_source(source: str) -> AvailabilitySource:
    """Convert a source name to the AvailabilitySource enum, or "none" when the name is unknown."""
    return (
        AvailabilitySource(source)
        if source in AvailabilitySource._value2member_map_
        else AvailabilitySource.none
    )


def _search_response_replay_ttl_seconds(response: SearchResponseV2) -> float:
    """Never replay live occupancy beyond its current-reading freshness window."""
    current_readings = [
        item.current_occupancy
        for item in [*response.recommendations, *response.unknown_price_alternatives]
    ]
    live_readings = [
        reading
        for reading in current_readings
        if reading is not None and reading.source == AvailabilitySource.live
    ]
    if not live_readings:
        return settings.SEARCH_V2_REPLAY_TTL_SECONDS
    if any(item.observed_at is None for item in live_readings):
        return 0.0
    remaining = min(
        (item.observed_at + STALE_AFTER - response.generated_at).total_seconds()
        for item in live_readings
        if item.observed_at is not None
    )
    # Leave a small margin for serialization and scheduling at the boundary.
    return max(0.0, min(settings.SEARCH_V2_REPLAY_TTL_SECONDS, remaining - 0.25))


@router.post("/search/v2", response_model=SearchResponseV2)
async def search_v2(
    body: SearchRequestV2,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    x_search_request_id: Annotated[str | None, Header(alias="X-Search-Request-Id")] = None,
    x_search_refresh: Annotated[bool, Header(alias="X-Search-Refresh")] = False,
) -> SearchResponseV2:
    """Ranked lot search. Repeated identical requests (same user, body and request id, or the same
    body hash) share one result for a short time, unless the client asks for a refresh with
    `X-Search-Refresh`.
    """
    # Stable client request IDs, or a deterministic body hash when omitted,
    # provide short-lived idempotency across retries and duplicate UI effects.
    # X-Search-Refresh explicitly requests new live data.
    request_json = json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    request_id = x_search_request_id or hashlib.sha256(request_json.encode()).hexdigest()
    if len(request_id) > 128 or not request_id.strip():
        raise AppError(VALIDATION, "X-Search-Request-Id must be 1-128 characters", 422)
    key = f"{user.id}:{request_id}:{request_json}"
    search_metrics.increment("logical_search_requests")
    return await search_replay.run(
        key,
        lambda: _search_v2_execute(body=body, user=user, session=session),
        refresh=x_search_refresh,
        ttl_for_result=_search_response_replay_ttl_seconds,
    )


async def _search_v2_execute(
    *, body: SearchRequestV2, user: User, session: AsyncSession
) -> SearchResponseV2:
    """Run a v2 search. Steps: find nearby lots in the database, read their occupancy, build
    candidates, drop closed lots, shortlist by distance, get driving and walking times (within
    the routing policy), estimate availability and price for the stay, apply the budget and
    walking limits, score and rank the candidates, and return the recommendations with messages
    about anything that was missing. Public lots only; private parking is a separate service.
    """
    started_at = time.perf_counter()
    search_metrics.increment("backend_executions")
    now = datetime.now(UTC)
    departure = body.departure_at or now
    arrival_time = body.arrival_at or departure
    if body.exit_at is not None and body.exit_at <= arrival_time:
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
    city = _canonical_city(body.city)
    rows = (
        await session.execute(
            select(PublicLot, dist_expr.label("distance_m")).where(
                PublicLot.city == city,
                PublicLot.lat.between(min_lat, max_lat),
                PublicLot.lon.between(min_lon, max_lon),
                dist_expr <= body.radius_m,
                visible_lots(),
            )
        )
    ).all()
    raw_candidates = [(lot, float(d)) for lot, d in rows]
    db_candidates = collapse_candidate_rows(
        raw_candidates,
        lot_id=lambda lot: lot.id,
        duplicate_key=lambda lot: str(getattr(lot, "source_id", "") or ""),
    )
    search_metrics.increment("canonical_candidates", len(db_candidates))
    total_candidates = len(db_candidates)
    duplicates_removed = len(raw_candidates) - total_candidates
    if duplicates_removed:
        logger.info(
            "Search V2 canonical identity collapsed %d duplicate rows (%d -> %d)",
            duplicates_removed,
            len(raw_candidates),
            total_candidates,
        )

    # 2. Batch occupancy.
    current_readings = await get_occupancies(
        session, [canonical_id for canonical_id, _, _ in db_candidates], now, now=now
    )

    # 3. Build candidates.
    candidates: list[_CandidateV2] = []
    for canonical_id, _lot, dist in db_candidates:
        reading = current_readings[canonical_id]
        candidates.append(
            _CandidateV2(
                lot_id=canonical_id,
                # Forecast/sample evidence is not validated for production ranking.
                status=reading.status if reading.source == "live" else LotStatus.UNKNOWN,
                confidence=reading.confidence if reading.source == "live" else 0.0,
                is_stale=reading.is_stale,
                source=reading.source if reading.source == "live" else "none",
                freshness_minutes=reading.freshness_minutes if reading.source == "live" else None,
                distance_m=dist,
            )
        )

    # 4. Hard constraints: remove closed lots before routing (saves AWS calls).
    constrained = ranking_v2.apply_hard_constraints(candidates, exclude_closed=True)
    for _, reason in constrained.removed:
        constraint_messages.append(reason)

    # 5. Shortlist by straight-line distance before AWS routing.
    by_availability = sorted(
        constrained.passed,
        key=lambda c: (ranking_v2.availability_tier(c), c.distance_m, c.lot_id),
    )
    shortlist = top_with_demo(by_availability, SHORTLIST_CAP, lambda c: c)
    lot_lookup: dict[str, PublicLot] = {canonical_id: lot for canonical_id, lot, _ in db_candidates}

    # 6. Routing — per-lot driving and walking ETAs, limited by routing_policy.
    #    Routing happens BEFORE pricing so each lot's parking_arrival_at informs
    #    the candidate-specific price window (INT-013).
    routing_active = False
    routed: list[_CandidateV2] = list(shortlist)

    if (
        body.routing_enabled
        and (body.origin is not None or body.max_walking_distance_m is not None)
        and settings.SEARCH_V2_ROUTING_ENABLED
    ):
        routing_active = True
        origin = (body.origin.lat, body.origin.lon) if body.origin is not None else None
        destination = (body.destination.lat, body.destination.lon)

        async def _estimate(call: Awaitable[_RouteValue], unavailable: str) -> _RouteValue | None:
            """Await a routing call. A refusal or failure becomes a message and a None result, so routing never breaks the search."""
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
            """Get the driving and walking estimates for one lot and return the candidate updated with them."""
            lot = lot_lookup[c.lot_id]
            drive_call = (
                _estimate(
                    routing_policy.drive(user.id, origin, (lot.lat, lot.lon), body.departure_at),
                    f"driving ETA unavailable for lot {c.lot_id}",
                )
                if origin is not None
                else asyncio.sleep(0, result=None)
            )
            drive_s, walk_result = await asyncio.gather(
                drive_call,
                _estimate(
                    routing_policy.walk(user.id, (lot.lat, lot.lon), destination),
                    f"walking ETA unavailable for lot {c.lot_id}",
                ),
            )
            drive_seconds = cast(int | None, drive_s)
            walking_result = cast(
                tuple[int, float | None]
                | tuple[int, float | None, list[tuple[float, float]] | None]
                | None,
                walk_result,
            )
            if walking_result is None:
                walking_seconds, walking_distance, walking_geometry = None, None, None
            elif len(walking_result) == 2:
                walking_seconds, walking_distance = walking_result
                walking_geometry = None
            else:
                walking_seconds, walking_distance, walking_geometry = walking_result
            return replace(
                c,
                drive_seconds=drive_seconds,
                walk_seconds=walking_seconds,
                walk_distance_m=walking_distance,
                walk_geometry=walking_geometry,
            )

        search_metrics.increment("driving_provider_calls", len(shortlist) if origin else 0)
        search_metrics.increment(
            "walking_provider_calls",
            len(shortlist) if body.max_walking_distance_m is not None else 0,
        )

        routed = list(await asyncio.gather(*[_route_lot(c) for c in shortlist]))

    elif body.routing_enabled and (body.origin or body.max_walking_distance_m is not None):
        degradation_messages.append("routing disabled by server policy")

    # 7. Walking-distance limit, if the driver asked for one (needs the walking legs above).
    if body.max_walking_distance_m is not None:
        walking_constraint = ranking_v2.apply_max_walking_distance(
            routed, body.max_walking_distance_m
        )
        for _, reason in walking_constraint.removed:
            constraint_messages.append(reason)
        routed = walking_constraint.passed

    # 8. Each candidate's own arrival time: the requested one, or departure plus its driving time.
    candidate_arrivals: dict[str, datetime | None] = {
        candidate.lot_id: body.arrival_at
        or (
            departure + _td(seconds=candidate.drive_seconds)
            if candidate.drive_seconds is not None
            else None
        )
        for candidate in routed
    }
    # 9. One batch of availability forecasts for those arrival times. A failure only removes
    #    the forecast and adds a message.
    prediction_requests = [
        PredictionRequest(
            lot_id=lot_id,
            forecast_issue_time=now,
            target_arrival_time=target,
            current_status=current_readings[lot_id].status.value,
            current_source=current_readings[lot_id].source,
            current_observed_at=current_readings[lot_id].observed_at,
            current_is_stale=current_readings[lot_id].is_stale,
            current_fetched_at=current_readings[lot_id].fetched_at,
        )
        for lot_id, target in candidate_arrivals.items()
        if target is not None
    ]
    prediction_failed = False
    try:
        if prediction_requests:
            search_metrics.increment("prediction_batches")
            search_metrics.increment("prediction_inference_calls", len(prediction_requests))
        predictions = predict_availability_batch(prediction_requests)
    except Exception:
        predictions = {}
        prediction_failed = True
        degradation_messages.append("arrival prediction unavailable")
    current_by_lot = {lot_id: current_readings[lot_id] for lot_id in candidate_arrivals}
    # A target-time LotStat forecast is a bounded, database-backed historical
    # aggregate. It is deliberately kept separate from V1.1 probabilities.
    historical_readings: dict[str, object] = {}
    historical_s3: dict[str, object] = {}
    long_targets = [
        (lot_id, target) for lot_id, target in candidate_arrivals.items() if target is not None
    ]
    if long_targets:
        try:
            for lot_id, target in long_targets:
                current_now = current_readings[lot_id]
                has_live_now = (
                    current_now.source == "live"
                    and not current_now.is_stale
                    and current_now.status != LotStatus.UNKNOWN
                )
                if (target - now).total_seconds() <= 30 * 60 and has_live_now:
                    # With a fresh live reading, real history is deliberately unused this
                    # close to arrival; only the development-only synthetic estimate may fill in.
                    historical_s3[lot_id] = await get_synthetic_evidence(lot_id, target)
                    continue
                historical_readings[lot_id] = (
                    await get_occupancies(session, [lot_id], target, now=now)
                )[lot_id]
                historical_s3[lot_id] = await get_historical_evidence(lot_id, target)
        except Exception:
            historical_readings = {}
    # No usable live reading (e.g. the municipal feed publishes no status): estimate the
    # status right now from history, flagged as source="forecast" so it is never shown as live.
    current_estimates: dict[str, LotStatus] = {}
    for lot_id in candidate_arrivals:
        reading = current_readings[lot_id]
        if (
            reading.source == "live"
            and not reading.is_stale
            and reading.status != LotStatus.UNKNOWN
        ):
            continue
        try:
            evidence = await get_historical_evidence(lot_id, now)
        except Exception:
            evidence = None
        raw_status = getattr(evidence, "status", None)
        try:
            estimated = LotStatus(str(getattr(raw_status, "value", raw_status)))
        except ValueError:
            continue
        if estimated in (LotStatus.AVAILABLE, LotStatus.LIMITED, LotStatus.FULL):
            current_estimates[lot_id] = estimated
    # 10. A probability may enter the ranking only in validated_real mode, after the release
    #     gate passed. Everything else stays a labelled estimate.
    trusted_probabilities = {
        lot_id: result.probability_available
        for lot_id, result in predictions.items()
        if (
            settings.PREDICTION_MODE == "validated_real"
            and settings.PREDICTION_RELEASE_GATE_PASSED
            and result.status == "validated_real"
            and result.probability_available is not None
        )
    }
    # 11. Put the occupancy facts on each candidate: only a live reading counts as a status;
    #     a forecast or missing reading becomes UNKNOWN with zero confidence.
    routed = [
        replace(
            candidate,
            status=(
                current_by_lot[candidate.lot_id].status
                if current_by_lot[candidate.lot_id].source == "live"
                else LotStatus.UNKNOWN
            ),
            confidence=(
                current_by_lot[candidate.lot_id].confidence
                if current_by_lot[candidate.lot_id].source == "live"
                else 0.0
            ),
            is_stale=(
                current_by_lot[candidate.lot_id].is_stale
                if current_by_lot[candidate.lot_id].source == "live"
                else False
            ),
            source=(
                current_by_lot[candidate.lot_id].source
                if current_by_lot[candidate.lot_id].source == "live"
                else "none"
            ),
            freshness_minutes=(
                current_by_lot[candidate.lot_id].freshness_minutes
                if current_by_lot[candidate.lot_id].source == "live"
                else None
            ),
            availability_probability=trusted_probabilities.get(candidate.lot_id),
        )
        for candidate in routed
    ]

    # A fixed exit that the driver cannot reach in time leaves no parking interval.
    if body.exit_at is not None and body.arrival_at is None:
        reachable: list[_CandidateV2] = []
        for c in routed:
            if (
                c.drive_seconds is not None
                and departure + _td(seconds=c.drive_seconds) >= body.exit_at
            ):
                constraint_messages.append("driver would arrive after the requested exit time")
            else:
                reachable.append(c)
        routed = reachable

    # Price the stay using the same tariff resolver and calculator as a stand-alone quote.
    priced: list[_CandidateV2] = []
    prices: dict[str, PriceEstimateSchema] = {}
    arrival_times: dict[str, datetime | None] = {}
    quote_windows: dict[str, tuple[datetime, datetime]] = {}
    for candidate in routed:
        arrival = candidate_arrivals[candidate.lot_id]
        exit_at = body.exit_at
        if arrival is not None and exit_at is None and body.duration_minutes is not None:
            exit_at = arrival + _td(minutes=body.duration_minutes)
        if arrival is not None and exit_at is not None:
            quote_windows[candidate.lot_id] = (arrival, exit_at)
    try:
        if quote_windows:
            search_metrics.increment("pricing_batches")
        batch_tariffs = await resolve_tariffs_for_stays(session, quote_windows)
    except Exception:
        batch_tariffs = {}
        degradation_messages.append("verified tariff quote unavailable")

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
            try:
                tariff, tariff_record = batch_tariffs[c.lot_id]
                minutes = billable_minutes(lot_exit.astimezone(UTC) - lot_arrival.astimezone(UTC))
                calc = calculate_price(
                    duration_minutes=minutes,
                    tariff=tariff,
                    arrival_at=lot_arrival,
                )
            except Exception:
                calc = None
                degradation_messages.append("verified tariff quote unavailable")
            price = (
                PriceEstimateSchema(
                    status=PriceStatus(calc.status),
                    tariff_confidence=(
                        TariffConfidence.verified
                        if calc.status == "exact" and tariff_record is not None
                        else TariffConfidence.published_estimate
                        if calc.status == "estimated" and tariff_record is not None
                        else TariffConfidence.partial
                        if tariff_record is not None
                        else TariffConfidence.unknown
                    ),
                    total_agorot=(
                        calc.total_agorot
                        if tariff_record is not None and calc.status in {"exact", "estimated"}
                        else None
                    ),
                    billed_hours=calc.billed_hours if calc.status == "exact" else None,
                    capped_by_daily_maximum=calc.capped_by_daily_maximum,
                    unavailable_reason=calc.reason,
                    tariff_source=tariff_record.source_name if tariff_record else None,
                    tariff_source_url=tariff_record.source_url if tariff_record else None,
                    tariff_verified_at=tariff_record.verified_at if tariff_record else None,
                    tariff_observed_at=tariff_record.collected_at if tariff_record else None,
                    applied_tariff_rules=applied_tariff_rules(
                        duration_minutes=minutes,
                        tariff=tariff,
                        calculation=calc,
                    ),
                    limitations=(
                        [*tariff.estimate_limitations, *calc.limitations]
                        if calc.status == "estimated"
                        else [
                            "No user-specific discount is included.",
                            "Tax treatment is not stated in the source.",
                        ]
                        if calc.status == "exact"
                        else [calc.reason or "No verified tariff rule set is available."]
                    ),
                )
                if calc is not None
                else PriceEstimateSchema(
                    status=PriceStatus.unavailable,
                    unavailable_reason="verified tariff lookup unavailable",
                )
            )
        prices[c.lot_id] = price
        priced.append(
            replace(
                c,
                total_cost_agorot=(
                    price.total_agorot
                    if price.status == PriceStatus.exact
                    and price.tariff_confidence == TariffConfidence.verified
                    or price.status == PriceStatus.estimated
                    and price.tariff_confidence == TariffConfidence.published_estimate
                    else None
                ),
                cost_status=(
                    price.status.value
                    if price.status == PriceStatus.exact
                    and price.tariff_confidence == TariffConfidence.verified
                    or price.status == PriceStatus.estimated
                    and price.tariff_confidence == TariffConfidence.published_estimate
                    else PriceStatus.unavailable.value
                ),
            )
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
        """Convert a scored candidate to the recommendation sent to the app: the lot's details,
        arrival times at the parking and at the destination, current and forecast availability,
        price, driving and walking legs, and the ranking explanation.
        """
        c = sc.candidate
        lot = lot_lookup[c.lot_id]

        drive_arrival = arrival_times[c.lot_id]
        dest_arrival: datetime | None = None
        if drive_arrival is not None and c.walk_seconds is not None:
            dest_arrival = drive_arrival + _td(seconds=c.walk_seconds)

        current = current_by_lot[c.lot_id]
        counted = current.free_spots is not None and lot.cv_enabled and bool(lot.capacity)
        prediction = predictions.get(c.lot_id)
        estimated_now = current_estimates.get(c.lot_id)
        if estimated_now is not None:
            current_occupancy = CurrentOccupancySchema(
                status=_lot_status_to_tier(estimated_now),
                source=AvailabilitySource.forecast,
                observed_at=None,
                freshness_minutes=None,
                is_stale=False,
                confidence=0.0,
            )
        else:
            current_occupancy = CurrentOccupancySchema(
                status=_lot_status_to_tier(current.status),
                source=_availability_source(current.source),
                observed_at=current.observed_at,
                freshness_minutes=current.freshness_minutes,
                is_stale=current.is_stale,
                confidence=current.confidence,
            )
        prediction_mode = (
            "production"
            if prediction
            and prediction.status == "validated_real"
            and settings.PREDICTION_MODE == "validated_real"
            and settings.PREDICTION_RELEASE_GATE_PASSED
            else "synthetic"
            if prediction and prediction.status == "synthetic_demo"
            else "shadow"
            if prediction and prediction.status.startswith("shadow")
            else "experimental"
            if prediction
            and prediction.status in {"experimental_v1", "experimental_unavailable"}
            and settings.ENV == "dev"
            and settings.PREDICTION_V1_PREVIEW_ENABLED
            else "unavailable"
        )
        production_probability_is_allowed = (
            prediction_mode == "production" and prediction and prediction.status == "validated_real"
        )
        arrival_prediction = ArrivalPredictionSchema(
            predicted_status=getattr(prediction, "predicted_status", "UNKNOWN"),
            target_arrival_at=prediction.target_arrival_time if prediction else None,
            issued_at=prediction.issued_at if prediction else now,
            horizon_minutes=prediction.horizon_minutes if prediction else None,
            model_horizon_minutes=prediction.model_horizon_minutes if prediction else None,
            availability_probability=(
                prediction.probability_available
                if prediction
                and (
                    prediction_mode in {"synthetic", "experimental"}
                    or production_probability_is_allowed
                )
                else None
            ),
            confidence=getattr(prediction, "confidence", None),
            reliability=getattr(prediction, "reliability", "insufficient_data"),
            serving_mode=prediction_mode,
            evidence_volume=getattr(prediction, "evidence_volume", 0),
            effective_sample_size=getattr(prediction, "effective_sample_size", None),
            contributing_factors=list(getattr(prediction, "contributing_factors", ())),
            model_version=prediction.model_version if prediction else None,
            source=prediction.source if prediction else None,
            limitations=list(prediction.limitations) if prediction else [],
            unavailable_reason=(
                prediction.unavailable_reason
                if prediction
                else (
                    "prediction provider unavailable"
                    if prediction_failed
                    else "candidate parking arrival is unknown"
                )
            ),
            validated_for_production=bool(
                prediction
                and prediction.status == "validated_real"
                and settings.PREDICTION_MODE == "validated_real"
                and settings.PREDICTION_RELEASE_GATE_PASSED
            ),
        )
        if arrival_prediction.predicted_status == "UNKNOWN":
            fallback = choose_fallback(
                status=current.status,
                issue_at=now,
                target_at=arrival_prediction.target_arrival_at or now,
                observed_at=current.observed_at,
                fetched_at=current.fetched_at,
                is_stale=current.is_stale,
                historical_probability=None,
                historical_synthetic=bool(getattr(historical_s3.get(c.lot_id), "synthetic", False)),
                historical_observed_at=(
                    getattr(historical_s3.get(c.lot_id), "observed_at", None)
                    or (prediction.issued_at if prediction else None)
                ),
                historical_status=(
                    getattr(historical_s3.get(c.lot_id), "status", None)
                    or (
                        getattr(historical_readings.get(c.lot_id), "status", None)
                        if getattr(historical_readings.get(c.lot_id), "source", None) == "forecast"
                        else None
                    )
                ),
            )
            arrival_prediction = arrival_prediction.model_copy(
                update={
                    "predicted_status": fallback.status.value
                    if fallback.status != LotStatus.UNKNOWN
                    else "UNKNOWN",
                    "estimate_source": fallback.source,
                    "evidence_timestamp": fallback.evidence_timestamp,
                    "estimate_type": fallback.estimate_type,
                    "research_only": fallback.research_only,
                    "unavailable_reason": fallback.reason or arrival_prediction.unavailable_reason,
                    "limitations": [
                        *arrival_prediction.limitations,
                        "Categorical fallback; no probability is implied.",
                    ],
                }
            )
        return RecommendedLotSchema(
            lot_id=c.lot_id,
            name=lot.name,
            lat=lot.lat,
            lon=lot.lon,
            address=lot.address,
            is_demo=c.lot_id == DEMO_LOT.id,
            parking_arrival_at=drive_arrival,
            destination_arrival_at=dest_arrival,
            driving=JourneyLegSchema(
                duration_seconds=c.drive_seconds,
                status=RouteStatus.exact
                if c.drive_seconds is not None
                else RouteStatus.unavailable,
                provider="amazon_location_routes_v2" if c.drive_seconds is not None else None,
            ),
            walking=JourneyLegSchema(
                duration_seconds=c.walk_seconds,
                status=RouteStatus.exact if c.walk_seconds is not None else RouteStatus.unavailable,
                provider="amazon_location_routes_v2" if c.walk_seconds is not None else None,
                distance_meters=c.walk_distance_m,
                calculated_at=now if c.walk_distance_m is not None else None,
                geometry=(
                    [CoordV2(lat=lat, lon=lon) for lat, lon in c.walk_geometry]
                    if c.walk_geometry is not None
                    else None
                ),
            ),
            price=prices[c.lot_id],
            availability=AvailabilityEvidenceSchema(
                tier=_lot_status_to_tier(c.status),
                source=_availability_source(c.source),
                observed_at=current.observed_at,
                is_stale=c.is_stale,
                freshness_minutes=c.freshness_minutes,
                confidence=c.confidence,
            ),
            current_occupancy=current_occupancy,
            arrival_prediction=arrival_prediction,
            capacity=lot.capacity if counted else None,
            free_spots=current.free_spots if counted else None,
            counts_source=current.counts_origin,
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

    # Final step: rank the priced candidates and return the top 3 (and up to 3 alternatives
    # whose price is unknown), with the counts and the messages collected on the way.
    response = SearchResponseV2(
        recommendations=[
            recommendation(item)
            for item in top_with_demo(
                ranking_v2.rank(priced, radius_m=body.radius_m), 3, lambda s: s.candidate
            )
        ],
        unknown_price_alternatives=[
            recommendation(item)
            for item in top_with_demo(
                ranking_v2.rank(unknown_prices, radius_m=body.radius_m), 3, lambda s: s.candidate
            )
        ],
        total_candidates=total_candidates,
        shortlisted=len(shortlist),
        routing_active=routing_active,
        generated_at=now,
        constraint_messages=list(dict.fromkeys(constraint_messages)),
        degradation_messages=list(dict.fromkeys(degradation_messages)),
    )
    search_metrics.observe_latency(time.perf_counter() - started_at)
    return response


@router.get("/search/v2/metrics", include_in_schema=False)
async def search_v2_metrics(
    _user: User = Depends(get_current_user),
) -> dict[str, int | float | None]:
    """Authenticated process-local execution counters, without request payloads."""
    return search_metrics.snapshot()
