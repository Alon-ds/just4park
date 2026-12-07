"""Shadow prediction evaluation.

Generates predictions without exposing them to production users.
Stores shadow predictions alongside actual outcomes for later evaluation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass
class ShadowPrediction:
    lot_id: str
    issued_at: datetime
    target_arrival: datetime
    horizon_minutes: int
    model_version: str
    predicted_probability: float | None
    predicted_status: str
    feature_version: str = ""
    context_version: str = ""
    actual_status: str | None = None
    actual_observed_at: datetime | None = None
    observation_match_quality: str = "pending"
    evaluation_status: str = "awaiting_outcome"


@dataclass
class ShadowEvaluationResult:
    total_predictions: int = 0
    matched_predictions: int = 0
    unmatched_predictions: int = 0
    correct_status: int = 0
    accuracy: float | None = None
    brier_score: float | None = None
    predictions_by_lot: dict[str, int] = field(default_factory=dict)
    predictions_by_hour: dict[int, int] = field(default_factory=dict)


class ShadowStore:
    """In-memory shadow prediction store for evaluation."""

    def __init__(self) -> None:
        self._predictions: list[ShadowPrediction] = []

    def record(self, prediction: ShadowPrediction) -> None:
        self._predictions.append(prediction)

    def match_outcome(
        self,
        lot_id: str,
        observed_at: datetime,
        actual_status: str,
        tolerance_minutes: int = 15,
    ) -> int:
        matched = 0
        tolerance = timedelta(minutes=tolerance_minutes)
        for p in self._predictions:
            if p.lot_id != lot_id or p.actual_status is not None:
                continue
            if abs(p.target_arrival - observed_at) <= tolerance:
                p.actual_status = actual_status
                p.actual_observed_at = observed_at
                p.observation_match_quality = "within_tolerance"
                p.evaluation_status = "matched"
                matched += 1
        return matched

    def evaluate(self) -> ShadowEvaluationResult:
        result = ShadowEvaluationResult(total_predictions=len(self._predictions))
        matched = [p for p in self._predictions if p.actual_status is not None]
        result.matched_predictions = len(matched)
        result.unmatched_predictions = result.total_predictions - len(matched)

        if not matched:
            return result

        correct = sum(1 for p in matched if p.predicted_status == p.actual_status)
        result.correct_status = correct
        result.accuracy = correct / len(matched) if matched else None

        POSITIVE = {"AVAILABLE", "LIMITED"}
        EVALUABLE = {"AVAILABLE", "LIMITED", "FULL"}
        probs = [
            p
            for p in matched
            if p.predicted_probability is not None and p.actual_status in EVALUABLE
        ]
        if probs:
            actual = [1.0 if p.actual_status in POSITIVE else 0.0 for p in probs]
            predicted = [p.predicted_probability for p in probs]
            result.brier_score = sum(
                (a - pr) ** 2
                for a, pr in zip(actual, predicted)  # noqa: B905
            ) / len(probs)

        for p in self._predictions:
            result.predictions_by_lot[p.lot_id] = result.predictions_by_lot.get(p.lot_id, 0) + 1
            h = p.target_arrival.hour
            result.predictions_by_hour[h] = result.predictions_by_hour.get(h, 0) + 1

        return result
