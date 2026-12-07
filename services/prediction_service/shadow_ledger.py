"""Best-effort persistence for shadow forecasts and later realized outcomes."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from services.prediction_service.serving import PredictionResult


async def record_shadow_forecasts(
    session: AsyncSession, results: dict[str, PredictionResult]
) -> None:
    rows = [
        {
            "lot_id": result.lot_id,
            "model_horizon_minutes": result.model_horizon_minutes,
            "model_version": result.model_version,
            "issued_at": result.issued_at,
            "target_arrival_at": result.target_arrival_time,
            "probability_available": result.probability_available,
            "source": result.source or "unknown",
        }
        for result in results.values()
        if result.probability_available is not None
        and result.model_horizon_minutes is not None
        and result.model_version is not None
    ]
    if not rows:
        return
    await session.execute(
        text("""
INSERT INTO prediction.shadow_forecasts
    (lot_id, model_horizon_minutes, model_version, issued_at, target_arrival_at,
     probability_available, source)
VALUES
    (:lot_id, :model_horizon_minutes, :model_version, :issued_at, :target_arrival_at,
     :probability_available, :source)
        """),
        rows,
    )


async def attach_realized_outcome(
    session: AsyncSession,
    *,
    lot_id: str,
    observed_at: datetime,
    available: bool,
) -> int:
    """Attach the first eligible real outcome to matching issued predictions."""
    at = observed_at.astimezone(UTC)
    result: Any = await session.execute(
        text("""
UPDATE prediction.shadow_forecasts
SET outcome_available = :available, outcome_observed_at = :observed_at
WHERE lot_id = :lot_id
  AND outcome_available IS NULL
  AND target_arrival_at <= :observed_at
  AND target_arrival_at > :observed_at - interval '5 minutes'
        """),
        {"lot_id": lot_id, "observed_at": at, "available": available},
    )
    return int(result.rowcount or 0)


async def load_shadow_evaluation_rows(session: AsyncSession) -> list[dict[str, object]]:
    """Read only matured real-model rows for sanitized offline evaluation."""
    result = await session.execute(
        text("""
SELECT model_horizon_minutes, model_version, issued_at, target_arrival_at,
       probability_available, source, outcome_available, outcome_observed_at
FROM prediction.shadow_forecasts
WHERE outcome_available IS NOT NULL
  AND source IN ('validated_model', 'real_occupancy_persistence')
        """)
    )
    return [dict(row) for row in result.mappings().all()]
