"""Batch prediction contract with fail-closed runtime modes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from services.shared.config import settings

PredictionMode = Literal["disabled", "synthetic_demo", "shadow", "validated_real"]


@dataclass(frozen=True)
class PredictionRequest:
    lot_id: str
    forecast_issue_time: datetime
    target_arrival_time: datetime


@dataclass(frozen=True)
class PredictionResult:
    lot_id: str
    target_arrival_time: datetime
    horizon_minutes: int
    probability_available: float | None
    prediction_status: str
    model_version: str | None
    validated_for_production: bool
    limitation: str | None


def _synthetic_probability(lot_id: str) -> float:
    """Stable fixture-only output; it is never real occupancy evidence."""
    if lot_id.endswith("candidate-b"):
        return 0.88
    if lot_id.endswith("candidate-c"):
        return 0.72
    return 0.56


def predict_availability_batch(
    requests: list[PredictionRequest],
) -> dict[str, PredictionResult]:
    mode: PredictionMode = settings.PREDICTION_MODE  # type: ignore[assignment]
    results: dict[str, PredictionResult] = {}
    for request in requests:
        issue = request.forecast_issue_time.astimezone(UTC)
        target = request.target_arrival_time.astimezone(UTC)
        horizon = max(0, round((target - issue).total_seconds() / 60))
        if mode == "synthetic_demo" and settings.ENV == "dev":
            results[request.lot_id] = PredictionResult(
                lot_id=request.lot_id,
                target_arrival_time=target,
                horizon_minutes=horizon,
                probability_available=_synthetic_probability(request.lot_id),
                prediction_status="synthetic_demo",
                model_version="fixture-v1",
                validated_for_production=False,
                limitation="synthetic fixture only; not real parking evidence",
            )
        elif mode == "shadow":
            results[request.lot_id] = PredictionResult(
                lot_id=request.lot_id,
                target_arrival_time=target,
                horizon_minutes=horizon,
                probability_available=None,
                prediction_status="shadow_unavailable",
                model_version=None,
                validated_for_production=False,
                limitation="no validated real prediction model is configured",
            )
        elif mode == "validated_real" and settings.PREDICTION_RELEASE_GATE_PASSED:
            results[request.lot_id] = PredictionResult(
                lot_id=request.lot_id,
                target_arrival_time=target,
                horizon_minutes=horizon,
                probability_available=None,
                prediction_status="unavailable",
                model_version=None,
                validated_for_production=False,
                limitation="release gate passed but no real serving model is registered",
            )
        else:
            results[request.lot_id] = PredictionResult(
                lot_id=request.lot_id,
                target_arrival_time=target,
                horizon_minutes=horizon,
                probability_available=None,
                prediction_status="disabled",
                model_version=None,
                validated_for_production=False,
                limitation="production forecast mode is disabled or release gate is unmet",
            )
    return results
