"""Real statistical baseline for parking availability prediction.

Estimates P(available | lot, weekday, hour) using verified historical observations.
All methods are empirical — no assumed probability distributions or arbitrary mappings.

Confidence (statistical uncertainty about the model) is separate from
availability_probability (the estimated chance of finding a free space).
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Asia/Jerusalem")
RECENCY_HALF_LIFE_DAYS = 14
MIN_OBSERVATIONS_FOR_ESTIMATE = 5
MIN_INDEPENDENT_DAYS = 2
SMOOTHING_PRIOR_WEIGHT = 2.0


@dataclass(frozen=True)
class Observation:
    lot_id: str
    observed_at: datetime
    available: bool
    weight: float = 1.0


@dataclass
class SlotEstimate:
    """Availability estimate for a (lot, weekday, hour) slot."""

    lot_id: str
    weekday: int
    hour: int
    probability: float | None
    raw_rate: float | None
    sample_count: int
    effective_sample_size: float
    independent_days: int
    is_smoothed: bool
    model_version: str = "empirical-baseline-v1"

    @property
    def has_estimate(self) -> bool:
        return self.probability is not None


@dataclass
class BaselineModel:
    """Empirical availability baseline trained on historical observations."""

    slot_estimates: dict[tuple[str, int, int], SlotEstimate] = field(default_factory=dict)
    global_rate: float | None = None
    lot_rates: dict[str, float] = field(default_factory=dict)
    lot_counts: dict[str, int] = field(default_factory=dict)
    training_cutoff: datetime | None = None
    training_observations: int = 0
    model_version: str = "empirical-baseline-v1"


def _is_available(status: str) -> bool | None:
    available_statuses = {"AVAILABLE", "LIMITED", "פנוי", "מעט"}
    full_statuses = {"FULL", "מלא"}
    if status in available_statuses:
        return True
    if status in full_statuses:
        return False
    return None


def prepare_observations(
    raw: list[tuple[str, datetime, str]],
    cutoff: datetime,
    window_days: int = 90,
) -> list[Observation]:
    """Convert raw (lot_id, observed_at, status) tuples to weighted observations.

    Applies: temporal bounds, status filtering, recency weighting.
    Does NOT deduplicate — caller is responsible for that.
    """
    half_life_secs = RECENCY_HALF_LIFE_DAYS * 86400
    window_start = cutoff - timedelta(days=window_days)
    result: list[Observation] = []
    for lot_id, observed_at, status in raw:
        if observed_at < window_start or observed_at > cutoff:
            continue
        avail = _is_available(status)
        if avail is None:
            continue
        age_secs = max((cutoff - observed_at).total_seconds(), 0.0)
        weight = math.exp(-math.log(2) * age_secs / half_life_secs)
        result.append(
            Observation(lot_id=lot_id, observed_at=observed_at, available=avail, weight=weight)
        )
    return result


def train_baseline(observations: list[Observation], cutoff: datetime) -> BaselineModel:
    """Train the empirical baseline from prepared observations."""
    model = BaselineModel(training_cutoff=cutoff, training_observations=len(observations))
    if not observations:
        return model

    total_w = sum(o.weight for o in observations)
    avail_w = sum(o.weight for o in observations if o.available)
    model.global_rate = avail_w / total_w if total_w > 0 else None

    lot_groups: dict[str, list[Observation]] = defaultdict(list)
    for o in observations:
        lot_groups[o.lot_id].append(o)

    for lot_id, lot_obs in lot_groups.items():
        tw = sum(o.weight for o in lot_obs)
        aw = sum(o.weight for o in lot_obs if o.available)
        model.lot_rates[lot_id] = aw / tw if tw > 0 else 0.0
        model.lot_counts[lot_id] = len(lot_obs)

    slot_groups: dict[tuple[str, int, int], list[Observation]] = defaultdict(list)
    for o in observations:
        local = o.observed_at.astimezone(LOCAL_TZ)
        key = (o.lot_id, local.weekday(), local.hour)
        slot_groups[key].append(o)

    for (lot_id, weekday, hour), slot_obs in slot_groups.items():
        tw = sum(o.weight for o in slot_obs)
        aw = sum(o.weight for o in slot_obs if o.available)
        raw_rate = aw / tw if tw > 0 else None
        n = len(slot_obs)
        sum_w2 = sum(o.weight**2 for o in slot_obs)
        ess = (tw**2 / sum_w2) if sum_w2 > 0 else 0.0
        days = len({o.observed_at.astimezone(LOCAL_TZ).date() for o in slot_obs})

        lot_rate = model.lot_rates.get(lot_id, model.global_rate)
        if n >= MIN_OBSERVATIONS_FOR_ESTIMATE and days >= MIN_INDEPENDENT_DAYS:
            probability = raw_rate
            is_smoothed = False
        elif n >= 1 and lot_rate is not None:
            smoothed = (aw + SMOOTHING_PRIOR_WEIGHT * lot_rate) / (tw + SMOOTHING_PRIOR_WEIGHT)
            probability = smoothed
            is_smoothed = True
        else:
            probability = None
            is_smoothed = False

        model.slot_estimates[(lot_id, weekday, hour)] = SlotEstimate(
            lot_id=lot_id,
            weekday=weekday,
            hour=hour,
            probability=probability,
            raw_rate=raw_rate,
            sample_count=n,
            effective_sample_size=ess,
            independent_days=days,
            is_smoothed=is_smoothed,
        )

    return model


@dataclass(frozen=True)
class PredictionResult:
    lot_id: str
    arrival_at: datetime
    availability_probability: float | None
    predicted_status: str
    confidence: float
    evidence_volume: int
    effective_sample_size: float
    independent_days: int
    is_smoothed: bool
    model_version: str
    limitations: list[str]


def predict(model: BaselineModel, lot_id: str, arrival_at: datetime) -> PredictionResult:
    """Generate a prediction for a specific lot and arrival time."""
    local = arrival_at.astimezone(LOCAL_TZ)
    key = (lot_id, local.weekday(), local.hour)
    estimate = model.slot_estimates.get(key)

    limitations: list[str] = []

    if estimate is None:
        lot_rate = model.lot_rates.get(lot_id)
        if lot_rate is not None:
            limitations.append("no_slot_data_using_lot_average")
            return PredictionResult(
                lot_id=lot_id,
                arrival_at=arrival_at,
                availability_probability=None,
                predicted_status="UNKNOWN",
                confidence=0.0,
                evidence_volume=model.lot_counts.get(lot_id, 0),
                effective_sample_size=0.0,
                independent_days=0,
                is_smoothed=False,
                model_version=model.model_version,
                limitations=["no_slot_data_using_lot_average", "insufficient_slot_evidence"],
            )
        return PredictionResult(
            lot_id=lot_id,
            arrival_at=arrival_at,
            availability_probability=None,
            predicted_status="UNKNOWN",
            confidence=0.0,
            evidence_volume=0,
            effective_sample_size=0.0,
            independent_days=0,
            is_smoothed=False,
            model_version=model.model_version,
            limitations=["no_data_for_lot"],
        )

    if estimate.is_smoothed:
        limitations.append("smoothed_low_evidence")
    if estimate.independent_days < 7:
        limitations.append(f"only_{estimate.independent_days}_independent_days")
    if model.training_observations < 1000:
        limitations.append("limited_training_data")

    prob = estimate.probability
    if prob is not None:
        if prob >= 0.5:
            status = "AVAILABLE"
        elif prob >= 0.2:
            status = "LIMITED"
        else:
            status = "FULL"
    else:
        status = "UNKNOWN"

    conf = min(estimate.effective_sample_size / 20.0, 1.0) if estimate.sample_count > 0 else 0.0

    return PredictionResult(
        lot_id=lot_id,
        arrival_at=arrival_at,
        availability_probability=prob,
        predicted_status=status,
        confidence=conf,
        evidence_volume=estimate.sample_count,
        effective_sample_size=estimate.effective_sample_size,
        independent_days=estimate.independent_days,
        is_smoothed=estimate.is_smoothed,
        model_version=model.model_version,
        limitations=limitations,
    )
