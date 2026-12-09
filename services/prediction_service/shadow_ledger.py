"""Immutable persistence and point-in-time evaluation for experimental forecasts."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from services.prediction_service.evaluation import match_outcome
from services.prediction_service.serving import PredictionResult
from services.prediction_service.v1 import FEATURE_SCHEMA_VERSION, MODEL_ID


async def record_shadow_forecasts(
    session: AsyncSession,
    results: dict[str, PredictionResult],
    *,
    feature_coverage: dict[str, dict[str, object]] | None = None,
) -> int:
    """Insert eligible V1 results once; synthetic and persistence baselines are excluded."""
    rows = []
    for result in results.values():
        if result.model_version != "1.0.0" or result.source not in {
            "experimental_v1",
            "manifest_declared_real_gis_training_candidates",
        }:
            continue
        if result.horizon_minutes <= 0:
            continue
        rows.append(
            {
                "prediction_id": uuid4(),
                "lot_id": result.lot_id,
                "model_id": MODEL_ID,
                "model_version": result.model_version,
                "issued_at": result.issued_at,
                "target_arrival_at": result.target_arrival_time,
                "horizon_minutes": result.horizon_minutes,
                "experimental_probability": result.probability_available,
                "serving_mode": "experimental",
                "feature_schema_version": FEATURE_SCHEMA_VERSION,
                "dataset_version": (feature_coverage or {})
                .get(result.lot_id, {})
                .get("dataset_sha256"),
                "feature_snapshot_reference": (feature_coverage or {})
                .get(result.lot_id, {})
                .get("collection_cycle_id"),
                "current_occupancy": (feature_coverage or {})
                .get(result.lot_id, {})
                .get("current_occupancy"),
                "event_active": (feature_coverage or {}).get(result.lot_id, {}).get("event_active"),
                "active_event_count": (feature_coverage or {})
                .get(result.lot_id, {})
                .get("active_event_count"),
                "closure_active": (feature_coverage or {})
                .get(result.lot_id, {})
                .get("closure_active"),
                "feature_coverage": json.dumps(
                    (feature_coverage or {}).get(result.lot_id, {}), sort_keys=True
                ),
                "source_provenance": result.source,
                "forecast_status": "issued"
                if result.probability_available is not None
                else "unsupported",
                "limitations": json.dumps(list(result.limitations)),
            }
        )
    if not rows:
        return 0
    result = await session.execute(
        text("""
INSERT INTO prediction.shadow_forecasts (
  prediction_id, lot_id, model_id, model_version, issued_at, target_arrival_at,
  horizon_minutes, experimental_probability, production_probability, serving_mode,
  feature_schema_version, dataset_version, feature_snapshot_reference,
  current_occupancy, event_active, active_event_count, closure_active,
  feature_coverage, source_provenance,
  forecast_status, limitations
) VALUES (
  :prediction_id, :lot_id, :model_id, :model_version, :issued_at, :target_arrival_at,
  :horizon_minutes, :experimental_probability, NULL, :serving_mode,
  :feature_schema_version, :dataset_version, :feature_snapshot_reference,
  :current_occupancy, :event_active, :active_event_count, :closure_active,
  CAST(:feature_coverage AS jsonb), :source_provenance,
  :forecast_status, CAST(:limitations AS jsonb)
)
ON CONFLICT (lot_id, model_id, model_version, issued_at, target_arrival_at) DO NOTHING
RETURNING prediction_id
        """),
        rows,
    )
    return len(result.fetchall())


async def evaluate_pending_forecasts(
    session: AsyncSession,
    *,
    now: datetime | None = None,
    tolerance_seconds: int = 300,
) -> dict[str, int]:
    """Attach nearest eligible, post-target GIS outcomes and append immutable evaluations.

    Observations must be real GIS samples, observed within the documented tolerance,
    fetched at or after the forecast target, and observed no later than fetched. A
    LIMITED result is retained as an observation but has no binary scoring label.
    """
    issued_at = (now or datetime.now(UTC)).astimezone(UTC)
    pending = await session.execute(
        text("""
SELECT f.prediction_id, f.lot_id, f.model_version, f.issued_at,
       f.target_arrival_at, f.horizon_minutes, f.experimental_probability,
       f.evaluation_version, previous.actual_fetched_at AS last_evaluation_fetched_at
FROM prediction.shadow_forecasts AS f
LEFT JOIN LATERAL (
  SELECT e.actual_fetched_at
  FROM prediction.shadow_evaluations AS e
  WHERE e.prediction_id=f.prediction_id
  ORDER BY e.evaluation_version DESC
  LIMIT 1
) AS previous ON true
WHERE f.forecast_status IN ('issued', 'unresolved', 'evaluated')
  AND f.target_arrival_at <= :now
ORDER BY f.target_arrival_at, f.lot_id
FOR UPDATE OF f SKIP LOCKED
        """),
        {"now": issued_at},
    )
    rows = pending.mappings().all()
    counts = {"pending": 0, "matched": 0, "missing": 0, "invalid": 0}
    for forecast in rows:
        counts["pending"] += 1
        observations_result = await session.execute(
            text("""
SELECT lot_id, observed_at, fetched_at, status, source, collection_cycle_id
FROM occupancy_snapshots
WHERE lot_id = :lot_id
  AND source IN ('live', 'cv')
  AND observed_at BETWEEN :from_at AND :to_at
  AND fetched_at >= :target_at
  AND observed_at <= fetched_at
  AND (:after_at IS NULL OR fetched_at > :after_at)
ORDER BY fetched_at, observed_at
            """),
            {
                "lot_id": forecast["lot_id"],
                "from_at": forecast["target_arrival_at"] - timedelta(seconds=tolerance_seconds),
                "to_at": forecast["target_arrival_at"] + timedelta(seconds=tolerance_seconds),
                "target_at": forecast["target_arrival_at"],
                "after_at": forecast["last_evaluation_fetched_at"],
            },
        )
        observations = [dict(row) for row in observations_result.mappings().all()]
        match = match_outcome(
            forecast["target_arrival_at"], observations, tolerance_seconds=tolerance_seconds
        )
        if match is None:
            counts["missing"] += 1
            if forecast["last_evaluation_fetched_at"] is None:
                await session.execute(
                    text("""
UPDATE prediction.shadow_forecasts SET forecast_status='unresolved'
WHERE prediction_id=:prediction_id AND forecast_status='issued'
                    """),
                    {"prediction_id": forecast["prediction_id"]},
                )
            continue
        version = int(forecast["evaluation_version"]) + 1
        probability = forecast["experimental_probability"]
        outcome = match["actual_binary_outcome"]
        brier = (
            (float(probability) - int(outcome)) ** 2
            if probability is not None and outcome is not None
            else None
        )
        log_loss = None
        if probability is not None and outcome is not None:
            from math import log

            clipped = min(max(float(probability), 1e-15), 1 - 1e-15)
            log_loss = -log(clipped if outcome else 1 - clipped)
        await session.execute(
            text("""
INSERT INTO prediction.shadow_evaluations (
  prediction_id, evaluation_version, actual_status, actual_binary_outcome,
  actual_observed_at, actual_fetched_at, matching_quality, matching_offset_seconds,
  brier_score, log_loss, source_provenance
) VALUES (
  :prediction_id, :evaluation_version, :actual_status, :actual_binary_outcome,
  :actual_observed_at, :actual_fetched_at, :matching_quality, :matching_offset_seconds,
  :brier_score, :log_loss, :source_provenance
)
            """),
            {
                "prediction_id": forecast["prediction_id"],
                "evaluation_version": version,
                **{key: value for key, value in match.items() if key != "collection_cycle_id"},
                "source_provenance": (
                    f"{match['source_provenance']};collection_cycle_id="
                    f"{match['collection_cycle_id']}"
                    if match.get("collection_cycle_id") is not None
                    else match["source_provenance"]
                ),
                "brier_score": brier,
                "log_loss": log_loss,
            },
        )
        await session.execute(
            text("""
UPDATE prediction.shadow_forecasts
SET forecast_status=:status, evaluation_version=:evaluation_version
WHERE prediction_id=:prediction_id
            """),
            {
                "status": "evaluated" if outcome is not None else "unresolved",
                "evaluation_version": version,
                "prediction_id": forecast["prediction_id"],
            },
        )
        counts["matched"] += 1
        if outcome is None:
            counts["invalid"] += 1
    return counts


async def load_shadow_evaluation_rows(session: AsyncSession) -> list[dict[str, Any]]:
    """Read immutable scored real-model outcomes for offline evaluation."""
    result = await session.execute(
        text("""
SELECT f.horizon_minutes AS model_horizon_minutes, f.model_version,
       f.experimental_probability AS probability_available,
       e.actual_binary_outcome AS outcome_available,
       e.actual_status, e.actual_observed_at, e.actual_fetched_at,
       f.source_provenance AS source, e.source_provenance AS outcome_source,
       e.brier_score, e.log_loss
FROM prediction.shadow_forecasts AS f
JOIN prediction.shadow_evaluations AS e USING (prediction_id)
WHERE e.actual_binary_outcome IS NOT NULL
  AND f.source_provenance = 'experimental_v1'
  AND f.experimental_probability IS NOT NULL
    """)
    )
    return [dict(row) for row in result.mappings().all()]
