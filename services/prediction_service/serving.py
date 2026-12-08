"""Candidate-specific forecast contract with fail-closed runtime modes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from numbers import Real
from typing import Any, Literal

from services.shared.config import settings

PredictionMode = Literal["disabled", "synthetic_demo", "shadow", "validated_real"]
SUPPORTED_MODEL_HORIZONS_MINUTES = (15, 30, 60, 120)


@dataclass(frozen=True)
class PredictionRequest:
    lot_id: str
    forecast_issue_time: datetime
    target_arrival_time: datetime
    current_status: str | None = None
    current_source: str | None = None
    current_observed_at: datetime | None = None
    current_is_stale: bool = False


@dataclass(frozen=True)
class PredictionResult:
    lot_id: str
    issued_at: datetime
    target_arrival_time: datetime
    horizon_minutes: int
    model_horizon_minutes: int | None
    probability_available: float | None
    status: str
    model_version: str | None
    source: str | None
    limitations: tuple[str, ...] = ()
    unavailable_reason: str | None = None


def _synthetic_probability(lot_id: str) -> float:
    """Stable fixture-only output; it is never real occupancy evidence."""
    if lot_id.endswith("candidate-b"):
        return 0.88
    if lot_id.endswith("candidate-c"):
        return 0.72
    return 0.56


def _nearest_supported_horizon(horizon_minutes: float) -> int | None:
    """Return a supported model horizon only within 30 seconds of its target."""
    return (
        min(
            SUPPORTED_MODEL_HORIZONS_MINUTES,
            key=lambda supported: abs(supported - horizon_minutes),
        )
        if min(abs(supported - horizon_minutes) for supported in SUPPORTED_MODEL_HORIZONS_MINUTES)
        <= 0.5
        else None
    )


def predict_availability_batch(
    requests: list[PredictionRequest],
    *,
    validated_models: dict[int, tuple[str, Callable[[PredictionRequest], float]]] | None = None,
) -> dict[str, PredictionResult]:
    """Predict each candidate at its parking arrival, abstaining when unsupported.

    Validated model entries are supplied only by trusted application wiring after
    release-gate evaluation; user requests cannot register models or set gate state.
    """
    mode: PredictionMode = settings.PREDICTION_MODE  # type: ignore[assignment]
    results: dict[str, PredictionResult] = {}
    for request in requests:
        issue = request.forecast_issue_time.astimezone(UTC)
        target = request.target_arrival_time.astimezone(UTC)
        exact_horizon = (target - issue).total_seconds() / 60
        horizon = round(exact_horizon)
        if horizon <= 0:
            model_horizon = None
        else:
            model_horizon = _nearest_supported_horizon(exact_horizon)
        common: dict[str, Any] = {
            "lot_id": request.lot_id,
            "issued_at": issue,
            "target_arrival_time": target,
            "horizon_minutes": horizon,
        }

        if mode == "synthetic_demo" and settings.ENV == "dev":
            results[request.lot_id] = PredictionResult(
                **common,
                model_horizon_minutes=model_horizon,
                probability_available=(
                    _synthetic_probability(request.lot_id) if model_horizon is not None else None
                ),
                status="synthetic_demo",
                model_version="fixture-v1",
                source="synthetic_fixture",
                limitations=(
                    ("synthetic fixture only; not real parking evidence",)
                    if model_horizon is not None
                    else ("synthetic fixture; unsupported horizon; probability withheld",)
                ),
                unavailable_reason=(
                    None if model_horizon is not None else "unsupported model horizon"
                ),
            )
        elif mode == "shadow":
            shadow_usable = (
                model_horizon is not None
                and request.current_source == "live"
                and not request.current_is_stale
                and request.current_status in {"AVAILABLE", "FULL"}
                and request.current_observed_at is not None
            )
            results[request.lot_id] = PredictionResult(
                **common,
                model_horizon_minutes=model_horizon,
                probability_available=(1.0 if request.current_status == "AVAILABLE" else 0.0)
                if shadow_usable
                else None,
                status="shadow" if shadow_usable else "shadow_unavailable",
                model_version="persistence-baseline-v1" if shadow_usable else None,
                source="real_occupancy_persistence" if shadow_usable else "shadow",
                limitations=(
                    ("shadow persistence baseline; uncalibrated; never user-facing",)
                    if shadow_usable
                    else ("requires fresh real AVAILABLE or FULL occupancy evidence",)
                ),
                unavailable_reason=(
                    None
                    if shadow_usable
                    else (
                        "unsupported model horizon"
                        if model_horizon is None
                        else "fresh real occupancy evidence is unavailable"
                    )
                ),
            )
        elif (
            mode == "validated_real"
            and settings.PREDICTION_RELEASE_GATE_PASSED
            and model_horizon is not None
            and validated_models is not None
            and model_horizon in validated_models
        ):
            model_version, predictor = validated_models[model_horizon]
            probability = predictor(request)
            valid_probability = (
                isinstance(probability, Real)
                and not isinstance(probability, bool)
                and isfinite(float(probability))
                and 0 <= float(probability) <= 1
            )
            if not valid_probability:
                usable_probability = None
                reason = "registered model returned an invalid probability"
                status = "unavailable"
            else:
                usable_probability = float(probability)
                reason = None
                status = "validated_real"
            results[request.lot_id] = PredictionResult(
                **common,
                model_horizon_minutes=model_horizon,
                probability_available=usable_probability,
                status=status,
                model_version=model_version,
                source="validated_model",
                unavailable_reason=reason,
            )
        elif mode == "validated_real":
            reason = (
                "unsupported model horizon"
                if model_horizon is None
                else "no validated real serving model is registered"
            )
            results[request.lot_id] = PredictionResult(
                **common,
                model_horizon_minutes=model_horizon,
                probability_available=None,
                status="unavailable",
                model_version=None,
                source=None,
                unavailable_reason=reason,
            )
        else:
            results[request.lot_id] = PredictionResult(
                **common,
                model_horizon_minutes=model_horizon,
                probability_available=None,
                status="disabled",
                model_version=None,
                source=None,
                unavailable_reason="prediction provider is disabled",
            )
    return results
