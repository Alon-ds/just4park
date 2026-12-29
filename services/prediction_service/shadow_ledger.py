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
    """Save V1 forecasts in the shadow ledger, so they can be checked against reality later.

    Only real V1 forecasts for a future time are saved. Demo (synthetic) results and simple
    baselines are skipped. Each forecast is saved once. Returns how many rows were inserted.
    """
    rows = []
    for result_key, result in results.items():
        if result.model_version != "1.0.0" or result.source not in {
            "experimental_v1",
            "manifest_declared_real_gis_training_candidates",
        }:
            continue
        if result.horizon_minutes <= 0:
            continue
        features = (feature_coverage or {}).get(
            result_key, (feature_coverage or {}).get(result.lot_id, {})
        )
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
                "dataset_version": features.get("dataset_sha256"),
                "feature_snapshot_reference": features.get("collection_cycle_id"),
                "current_occupancy": features.get("current_occupancy"),
                "event_active": features.get("event_active"),
                "active_event_count": features.get("active_event_count"),
                "closure_active": features.get("closure_active"),
                "feature_coverage": json.dumps(features, sort_keys=True),
                "source_provenance": result.source,
                "forecast_status": "issued"
                if result.probability_available is not None
                else "unsupported",
                "limitations": json.dumps(list(result.limitations)),
            }
        )
    if not rows:
        return 0
    insert_result = await session.execute(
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
    return len(insert_result.fetchall())


async def evaluate_pending_forecasts(
    session: AsyncSession,
    *,
    now: datetime | None = None,
    tolerance_seconds: int = 300,
) -> dict[str, int]:
    """Compare saved forecasts with what really happened, and save the result.

    For each forecast whose target time has passed, it finds the nearest real GIS reading: observed
    within the tolerance (5 minutes), fetched at or after the target time, and observed no later
    than fetched. The evaluation is added as a new row and is never changed afterwards. A LIMITED
    outcome is kept but gets no yes/no score. Returns counts.
    """
    issued_at = (now or datetime.now(UTC)).astimezone(UTC)
    pending_count = await session.execute(
        text("""
SELECT count(*)
FROM prediction.shadow_forecasts
WHERE forecast_status IN ('issued', 'unresolved')
  AND experimental_probability IS NOT NULL
  AND target_arrival_at <= :now
        """),
        {"now": issued_at},
    )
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
  AND EXISTS (
    SELECT 1
    FROM occupancy_snapshots AS candidate
    WHERE candidate.lot_id=f.lot_id
      AND candidate.source IN ('live', 'cv')
      AND candidate.observed_at BETWEEN f.target_arrival_at - make_interval(secs => :tolerance)
                                    AND f.target_arrival_at + make_interval(secs => :tolerance)
      AND candidate.fetched_at >= f.target_arrival_at
      AND candidate.observed_at <= candidate.fetched_at
      AND (previous.actual_fetched_at IS NULL
           OR candidate.fetched_at > previous.actual_fetched_at)
  )
ORDER BY f.target_arrival_at, f.lot_id
FOR UPDATE OF f SKIP LOCKED
        """),
        {"now": issued_at, "tolerance": tolerance_seconds},
    )
    rows = pending.mappings().all()
    counts = {
        "pending": int(pending_count.scalar_one()),
        "matched": 0,
        "missing": 0,
        "invalid": 0,
    }
    for forecast in rows:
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
            if isinstance(probability, int | float) and isinstance(outcome, bool)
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
    """Read all saved V1 forecasts together with their latest evaluation result, for scoring and
    reports.
    """
    result = await session.execute(
        text("""
SELECT f.lot_id, f.horizon_minutes AS model_horizon_minutes, f.model_version,
       f.experimental_probability AS probability_available,
       e.actual_binary_outcome AS outcome_available,
       e.actual_status, e.actual_observed_at, e.actual_fetched_at,
       f.source_provenance AS source, e.source_provenance AS outcome_source,
       e.brier_score, e.log_loss, f.forecast_status, f.current_occupancy,
       NULLIF(f.feature_coverage->>'fallback_level', '')::integer AS fallback_level,
       NULLIF(f.feature_coverage->>'persistence_probability', '')::double precision
         AS persistence_probability,
       NULLIF(f.feature_coverage->>'historical_probability', '')::double precision
         AS historical_probability,
       NULLIF(f.feature_coverage->>'target_local_hour', '')::integer AS target_local_hour,
       f.feature_coverage->>'target_day_type' AS target_day_type,
       f.target_arrival_at, e.evaluation_version
FROM prediction.shadow_forecasts AS f
LEFT JOIN LATERAL (
  SELECT ev.actual_binary_outcome, ev.actual_status, ev.actual_observed_at,
         ev.actual_fetched_at, ev.source_provenance, ev.brier_score,
         ev.log_loss, ev.evaluation_version
  FROM prediction.shadow_evaluations AS ev
  WHERE ev.prediction_id=f.prediction_id
  ORDER BY ev.evaluation_version DESC
  LIMIT 1
) AS e ON true
WHERE f.model_id='parking-availability-v1'
  AND f.source_provenance IN (
    'experimental_v1', 'manifest_declared_real_gis_training_candidates'
  )
    """)
    )
    return [dict(row) for row in result.mappings().all()]
