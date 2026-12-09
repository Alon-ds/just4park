"""Opt-in, single-process shadow cycle orchestration; scheduling stays external."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from services.prediction_service.registry import load_registered_experimental_model
from services.prediction_service.serving import PredictionResult
from services.prediction_service.shadow_ledger import (
    evaluate_pending_forecasts,
    record_shadow_forecasts,
)
from services.prediction_service.v1 import JERUSALEM, MODEL_ID
from services.shared.config import settings

SHADOW_CADENCE_SECONDS = 600
SHADOW_EVALUATION_HORIZONS_MINUTES = (10, 30, 60, 120, 180, 360, 720, 1440, 2880)
_WORKER_LOCK_ID = 4_260_810_903
logger = logging.getLogger(__name__)
ForecastFactory = Callable[
    [AsyncSession, datetime, tuple[int, ...]],
    Awaitable[tuple[dict[str, Any], dict[str, dict[str, object]]]],
]


async def registered_v1_forecast_factory(
    session: AsyncSession,
    issue_at: datetime,
    horizons: tuple[int, ...],
) -> tuple[dict[str, PredictionResult], dict[str, dict[str, object]]]:
    """Forecast the latest real GIS context for registered V1 lots and horizons."""
    if not settings.PREDICTION_V1_ARTIFACT_ROOT:
        raise ValueError("registered V1 artifact root is not configured")
    registration = await session.execute(
        text("""
SELECT model_version, dataset_sha256, supported_lots
FROM prediction.model_registry
WHERE model_id=:model_id AND lifecycle_state='experimental'
ORDER BY trained_at DESC, model_version DESC LIMIT 1
        """),
        {"model_id": MODEL_ID},
    )
    metadata = registration.mappings().one_or_none()
    if metadata is None:
        raise ValueError("no experimental V1 model is registered")
    model = await load_registered_experimental_model(
        session,
        allowed_root=settings.PREDICTION_V1_ARTIFACT_ROOT,
        model_id=MODEL_ID,
        model_version=metadata["model_version"],
    )
    current_result = await session.execute(
        text("""
SELECT DISTINCT ON (s.lot_id)
       s.lot_id, s.status::text AS status, s.source, s.observed_at, s.fetched_at,
       s.collection_cycle_id, l.name, l.latitude, l.longitude
FROM occupancy_snapshots AS s
JOIN public_lots AS l ON l.id=s.lot_id
WHERE s.lot_id=ANY(CAST(:lot_ids AS text[]))
ORDER BY s.lot_id, s.fetched_at DESC, s.id DESC
        """),
        {"lot_ids": list(metadata["supported_lots"])},
    )
    current_by_lot = {str(row["lot_id"]): dict(row) for row in current_result.mappings().all()}
    results: dict[str, PredictionResult] = {}
    coverage: dict[str, dict[str, object]] = {}
    for lot_id in metadata["supported_lots"]:
        lot = current_by_lot.get(str(lot_id), {})
        source = lot.get("source")
        status = lot.get("status")
        observed_at = lot.get("observed_at")
        fetched_at = lot.get("fetched_at")
        cycle_id = lot.get("collection_cycle_id")
        coverage[str(lot_id)] = {
            "dataset_sha256": str(metadata["dataset_sha256"]),
            "current_occupancy": status,
            "current_source": source,
            "current_observed_at": observed_at.isoformat() if observed_at else None,
            "current_fetched_at": fetched_at.isoformat() if fetched_at else None,
            "collection_cycle_id": str(cycle_id) if cycle_id is not None else None,
            "freshness_seconds": (
                (issue_at - fetched_at).total_seconds()
                if isinstance(fetched_at, datetime)
                else None
            ),
            "event_source_coverage": "unknown",
            "event_active": None,
            "active_event_count": 0,
            "closure_active": None,
        }
        for horizon in horizons:
            target = issue_at + timedelta(minutes=horizon)
            inference = model.predict(
                lot_id=str(lot_id),
                issue_at=issue_at,
                arrival_at=target,
                current_status=str(status) if status is not None else None,
                current_source=str(source) if source is not None else None,
                current_observed_at=observed_at if isinstance(observed_at, datetime) else None,
                current_fetched_at=fetched_at if isinstance(fetched_at, datetime) else None,
            )
            result_key = f"{lot_id}:{horizon}"
            local_target = target.astimezone(JERUSALEM)
            coverage[result_key] = {
                **coverage[str(lot_id)],
                "historical_probability": inference.historical_probability,
                "persistence_probability": (
                    1.0
                    if status == "AVAILABLE"
                    else 0.0
                    if status == "FULL"
                    else None
                ),
                "fallback_level": inference.fallback_level,
                "sample_count": inference.sample_count,
                "distinct_observation_days": inference.distinct_observation_days,
                "target_local_date": local_target.date().isoformat(),
                "target_local_hour": local_target.hour,
                "target_day_type": "weekend" if local_target.weekday() >= 4 else "weekday",
            }
            results[result_key] = PredictionResult(
                lot_id=str(lot_id),
                issued_at=issue_at,
                target_arrival_time=target,
                horizon_minutes=horizon,
                model_horizon_minutes=inference.rounded_horizon_minutes,
                probability_available=inference.base_probability,
                status=(
                    "experimental_v1"
                    if inference.base_probability is not None
                    else "experimental_unavailable"
                ),
                model_version=inference.model_version,
                source=inference.provenance_class,
                limitations=inference.limitations,
                unavailable_reason=inference.unavailable_reason,
                historical_probability=inference.historical_probability,
                current_conditional_probability=inference.current_conditional_probability,
                historical_weight=inference.historical_weight,
                current_occupancy_weight=inference.current_occupancy_weight,
                evidence_volume=inference.evidence_volume,
                reliability=inference.reliability,
                validated_for_production=False,
            )
    return results, coverage


async def run_shadow_cycle(
    session_factory: async_sessionmaker[AsyncSession],
    forecast_factory: ForecastFactory = registered_v1_forecast_factory,
    *,
    now: datetime | None = None,
    retries: int = 3,
    retry_delay_seconds: float = 0.25,
) -> dict[str, object]:
    """Run one immutable issuance cycle with an advisory lock and bounded retries.

    The caller owns scheduling (recommended interval: 600 seconds). Each run uses
    its actual issue timestamp; missed intervals are not backfilled. A database
    uniqueness key makes a repeated issuance idempotent.
    """
    if not settings.PREDICTION_SHADOW_LEDGER_ENABLED:
        return {"status": "disabled", "issued": 0, "evaluations": 0}
    if retries < 1 or retries > 5:
        raise ValueError("shadow worker retries must be between 1 and 5")
    issue_at = (now or datetime.now(UTC)).astimezone(UTC)
    for attempt in range(1, retries + 1):
        try:
            async with session_factory() as session, session.begin():
                lock = await session.execute(
                    text("SELECT pg_try_advisory_xact_lock(:lock_id)"),
                    {"lock_id": _WORKER_LOCK_ID},
                )
                if not lock.scalar_one():
                    return {"status": "busy", "issued": 0, "evaluations": 0}
                results, coverage = await forecast_factory(
                    session, issue_at, SHADOW_EVALUATION_HORIZONS_MINUTES
                )
                issued = await record_shadow_forecasts(session, results, feature_coverage=coverage)
                evaluations = await evaluate_pending_forecasts(session, now=issue_at)
            return {
                "status": "success",
                "issue_at": issue_at.isoformat(),
                "issued": issued,
                "evaluations": evaluations,
                "attempt": attempt,
            }
        except Exception as error:
            if attempt == retries:
                return {
                    "status": "failed",
                    "issue_at": issue_at.isoformat(),
                    "attempt": attempt,
                    "error_type": type(error).__name__,
                }
            await asyncio.sleep(retry_delay_seconds * attempt)
    raise AssertionError("unreachable retry state")


def shadow_worker_health(*, enabled: bool | None = None) -> dict[str, object]:
    """Expose safe worker diagnostics without credentials, paths, or DB contents."""
    active = settings.PREDICTION_SHADOW_LEDGER_ENABLED if enabled is None else enabled
    return {
        "enabled": active,
        "cadence_seconds": SHADOW_CADENCE_SECONDS,
        "evaluation_horizons_minutes": list(SHADOW_EVALUATION_HORIZONS_MINUTES),
        "single_worker_lock": "postgres_transaction_advisory",
        "production_probability_enabled": False,
    }


async def run_forever() -> None:
    """Run on a 600-second cadence; missed cycles are skipped without backfill."""
    if not settings.PREDICTION_SHADOW_LEDGER_ENABLED:
        logger.info(json.dumps({"worker": "prediction-shadow-v1", **shadow_worker_health()}))
        return
    if settings.ENV != "dev":
        raise RuntimeError("the experimental shadow worker is restricted to ENV=dev")
    from services.shared.database import SessionLocal, engine

    try:
        while True:
            cycle_start = time.monotonic()
            outcome = await run_shadow_cycle(SessionLocal, registered_v1_forecast_factory)
            logger.info(json.dumps({"worker": "prediction-shadow-v1", **outcome}, sort_keys=True))
            await asyncio.sleep(max(0.0, SHADOW_CADENCE_SECONDS - (time.monotonic() - cycle_start)))
    finally:
        await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    asyncio.run(run_forever())


if __name__ == "__main__":
    main()
