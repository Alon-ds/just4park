"""Candidate-specific forecast contract with fail-closed runtime modes."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from math import isfinite
from numbers import Real
from typing import Any, Literal

from services.shared.config import settings

PredictionMode = Literal[
    "disabled", "synthetic_demo", "shadow", "validated_real", "experimental_preview"
]
SUPPORTED_MODEL_HORIZONS_MINUTES = (15, 30, 60, 120)


@dataclass(frozen=True)
class PredictionRequest:
    """Input of a forecast: the lot, when the forecast is made, the planned arrival time, and what
    is known about the lot's current status (and how fresh it is), plus optional research
    context.
    """

    lot_id: str
    forecast_issue_time: datetime
    target_arrival_time: datetime
    current_status: str | None = None
    current_source: str | None = None
    current_observed_at: datetime | None = None
    current_is_stale: bool = False
    current_fetched_at: datetime | None = None
    research_context: dict[str, object] | None = None


@dataclass(frozen=True)
class PredictionResult:
    """Output of a forecast: the probability of availability (or None when unavailable), its
    status, model version and source, the horizon, the history and current-status parts with
    their weights, and the reliability, limitations and reason when no probability is given.
    """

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
    exact_horizon_minutes: float | None = None
    historical_probability: float | None = None
    current_conditional_probability: float | None = None
    historical_weight: float | None = None
    current_occupancy_weight: float | None = None
    evidence_volume: int = 0
    reliability: str = "insufficient_data"
    validated_for_production: bool = False


@lru_cache(maxsize=2)
def _load_v1_artifact_cached(artifact_path: str, artifact_root: str, artifact_sha256: str):
    """Load the V1 model from its JSON artifact, but only if the file's checksum equals the
    expected one and it is inside the allowed folder. The result is cached, so the file is read
    once per artifact.
    """
    from services.prediction_service.registry import load_trusted_json_artifact
    from services.prediction_service.v1 import HistoricalParkingModel

    payload = load_trusted_json_artifact(
        artifact_path,
        expected_sha256=artifact_sha256,
        allowed_root=artifact_root,
    )
    return HistoricalParkingModel.from_artifact(payload)


def _configured_v1_model():
    """The V1 model for the preview mode, or None. It is used only in the dev environment with the
    preview flag on and the artifact path, root and checksum set, and any load error gives None
    (fails closed).
    """
    if settings.ENV != "dev" or not settings.PREDICTION_V1_PREVIEW_ENABLED:
        return None
    if not (
        settings.PREDICTION_V1_ARTIFACT_PATH
        and settings.PREDICTION_V1_ARTIFACT_ROOT
        and settings.PREDICTION_V1_ARTIFACT_SHA256
    ):
        return None
    try:
        return _load_v1_artifact_cached(
            settings.PREDICTION_V1_ARTIFACT_PATH,
            settings.PREDICTION_V1_ARTIFACT_ROOT,
            settings.PREDICTION_V1_ARTIFACT_SHA256,
        )
    except (OSError, ValueError):
        return None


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
    experimental_v1_model: Any | None = None,
) -> dict[str, PredictionResult]:
    """Predict each candidate at its parking arrival, abstaining when unsupported.

    The result depends on `settings.PREDICTION_MODE`:
      synthetic_demo        fixed fixture numbers (dev only), never real evidence.
      shadow                no probability; a persistence baseline is only a comparison.
      experimental_preview  the V1 model's probability, marked not validated for production
                            (dev only, needs a valid, checksum-verified artifact).
      validated_real        a probability only for a model registered by trusted code for that
                            horizon and only when the release gate passed; otherwise none.
      anything else         "disabled", no probability.
    A horizon counts as supported only within 30 seconds of 15, 30, 60 or 120 minutes. Identical
    requests are answered once. Any missing model or invalid output gives no probability.

    Validated model entries are supplied only by trusted application wiring after
    release-gate evaluation; user requests cannot register models or set gate state.
    """
    mode: PredictionMode = settings.PREDICTION_MODE  # type: ignore[assignment]
    preview_model = experimental_v1_model
    if mode == "experimental_preview" and settings.ENV == "dev":
        preview_model = preview_model or _configured_v1_model()
    results: dict[str, PredictionResult] = {}
    unique_requests: list[PredictionRequest] = []
    seen_inputs: set[str] = set()
    for request in requests:
        input_key = json.dumps(
            {
                "lot_id": request.lot_id,
                "forecast_issue_time": request.forecast_issue_time.astimezone(UTC).isoformat(),
                "target_arrival_time": request.target_arrival_time.astimezone(UTC).isoformat(),
                "current_status": request.current_status,
                "current_source": request.current_source,
                "current_observed_at": (
                    request.current_observed_at.astimezone(UTC).isoformat()
                    if request.current_observed_at
                    else None
                ),
                "current_is_stale": request.current_is_stale,
                "current_fetched_at": (
                    request.current_fetched_at.astimezone(UTC).isoformat()
                    if request.current_fetched_at
                    else None
                ),
                "research_context": request.research_context,
            },
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )
        if input_key not in seen_inputs:
            seen_inputs.add(input_key)
            unique_requests.append(request)

    for request in unique_requests:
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
            "exact_horizon_minutes": exact_horizon,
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
            results[request.lot_id] = PredictionResult(
                **common,
                model_horizon_minutes=model_horizon,
                probability_available=None,
                status="shadow_unavailable",
                model_version="persistence-baseline-v1",
                source="shadow",
                limitations=(
                    "persistence is a comparison baseline only; future probability withheld",
                ),
                unavailable_reason=(
                    "unsupported model horizon"
                    if model_horizon is None
                    else "persistence baseline does not validate a future state"
                ),
            )
        elif (
            mode == "experimental_preview"
            and settings.ENV == "dev"
            and settings.PREDICTION_V1_PREVIEW_ENABLED
        ):
            if preview_model is None:
                results[request.lot_id] = PredictionResult(
                    **common,
                    model_horizon_minutes=None,
                    probability_available=None,
                    status="experimental_unavailable",
                    model_version=None,
                    source="experimental_v1",
                    limitations=(
                        "local experimental preview is enabled but no valid model is loaded",
                    ),
                    unavailable_reason="V1 model artifact is missing, incompatible, or corrupt",
                )
                continue
            try:
                inference = preview_model.predict(
                    lot_id=request.lot_id,
                    issue_at=issue,
                    arrival_at=target,
                    current_status=request.current_status,
                    current_source=request.current_source,
                    current_observed_at=request.current_observed_at,
                    current_fetched_at=request.current_fetched_at,
                    current_is_stale=request.current_is_stale,
                    context=request.research_context,
                )
            except (ValueError, OSError):
                inference = None
            if inference is None or inference.base_probability is None:
                results[request.lot_id] = PredictionResult(
                    **common,
                    model_horizon_minutes=(
                        inference.rounded_horizon_minutes if inference is not None else None
                    ),
                    probability_available=None,
                    status="experimental_unavailable",
                    model_version=(inference.model_version if inference is not None else None),
                    source="experimental_v1",
                    limitations=(
                        inference.limitations
                        if inference is not None
                        else ("experimental inference failed closed",)
                    ),
                    unavailable_reason=(
                        inference.unavailable_reason
                        if inference is not None
                        else "experimental inference unavailable"
                    ),
                    historical_probability=(
                        inference.historical_probability if inference is not None else None
                    ),
                    current_conditional_probability=(
                        inference.current_conditional_probability if inference is not None else None
                    ),
                    historical_weight=(
                        inference.historical_weight if inference is not None else None
                    ),
                    current_occupancy_weight=(
                        inference.current_occupancy_weight if inference is not None else None
                    ),
                    evidence_volume=(inference.evidence_volume if inference is not None else 0),
                    reliability="insufficient_data",
                    validated_for_production=False,
                )
                continue
            results[request.lot_id] = PredictionResult(
                **common,
                model_horizon_minutes=inference.rounded_horizon_minutes,
                probability_available=inference.base_probability,
                status="experimental_v1",
                model_version=inference.model_version,
                source="manifest_declared_real_gis_training_candidates",
                limitations=inference.limitations,
                unavailable_reason=None,
                historical_probability=inference.historical_probability,
                current_conditional_probability=inference.current_conditional_probability,
                historical_weight=inference.historical_weight,
                current_occupancy_weight=inference.current_occupancy_weight,
                evidence_volume=inference.evidence_volume,
                reliability=(
                    "low" if inference.historical_probability is not None else "insufficient_data"
                ),
                validated_for_production=False,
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
