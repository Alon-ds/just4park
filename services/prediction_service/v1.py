"""Interpretable, research-only historical parking availability model V1."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

JERUSALEM = ZoneInfo("Asia/Jerusalem")
MODEL_ID = "parking-availability-v1"
MODEL_VERSION = "1.1.0"
FEATURE_SCHEMA_VERSION = "parking-v1-history-transition-1"
CURRENT_OCCUPANCY_WEIGHT_ANCHORS: tuple[tuple[int, float], ...] = (
    (10, 0.45),
    (20, 0.375),
    (30, 0.30),
    (60, 0.15),
    (90, 0.10),
    (120, 0.05),
    (180, 0.0),
)
ELIGIBLE_STATUSES = {"AVAILABLE", "LIMITED", "FULL"}


@dataclass(frozen=True)
class V1Config:
    """Tunable thresholds of the V1 model: the minimum samples and distinct days needed before a
    history or transition estimate is trusted, the time tolerances, the Beta prior, and how old
    the current reading may be.
    """

    min_history_samples: int = 5
    min_history_days: int = 3
    min_transition_samples: int = 5
    min_transition_days: int = 2
    global_transition_samples: int = 20
    global_transition_days: int = 3
    transition_tolerance_seconds: int = 150
    history_time_window_minutes: int = 30
    beta_prior_alpha: float = 1.0
    beta_prior_beta: float = 1.0
    current_max_age_seconds: int = 600


DEFAULT_CONFIG = V1Config()


@dataclass(frozen=True)
class Observation:
    """One recorded lot status: when it was observed, when we fetched it, its status, and the
    binary `available` label used for training (None when the status cannot be turned into a
    label).
    """

    lot_id: str
    observed_at: datetime
    fetched_at: datetime
    status: str
    available: bool | None = None
    training_eligible: bool = True


@dataclass(frozen=True)
class HistoryEstimate:
    """Probability that a lot is available at the arrival time, based on past observations of the
    same weekday or day type and time of day. Carries the sample sizes, the fallback level used,
    and the reason when no estimate could be made.
    """

    probability: float | None
    sample_count: int
    distinct_observation_days: int
    effective_sample_size: float | None
    historical_coverage: float | None
    fallback_level: int
    provenance_class: str
    latest_evidence_at: datetime | None
    limitations: tuple[str, ...] = ()
    unavailable_reason: str | None = None
    dependence_status: str = "unidentified"
    dependence_method: str = "not_estimated"
    correction_rows_collapsed: int = 0


@dataclass(frozen=True)
class TransitionEstimate:
    """Probability that a lot is available after `horizon_minutes`, given its status now, based on
    how often past observations changed from that status to an available one over that horizon.
    """

    probability: float | None
    sample_count: int
    distinct_observation_days: int
    fallback_level: int
    source_state: str
    horizon_minutes: int
    limitations: tuple[str, ...] = ()
    effective_sample_size: float | None = None
    dependence_status: str = "unidentified"


@dataclass(frozen=True)
class V1Prediction:
    """The final V1 forecast for one lot and arrival time: the history and current-status parts,
    their weights, the combined probability, and the evidence, limitations and reliability
    behind it.
    """

    lot_id: str
    issue_at: datetime
    arrival_at: datetime
    exact_horizon_minutes: float
    rounded_horizon_minutes: int
    historical_probability: float | None
    current_conditional_probability: float | None
    historical_weight: float | None
    current_occupancy_weight: float | None
    base_probability: float | None
    model_version: str
    sample_count: int
    distinct_observation_days: int
    effective_sample_size: float | None
    historical_coverage: float | None
    fallback_level: int
    provenance_class: str
    evidence_volume: int
    reliability: str
    current_fetched_at: datetime | None
    provider_status_changed_at: datetime | None
    current_status: str | None
    current_state_age_seconds: float | None
    limitations: tuple[str, ...]
    unavailable_reason: str | None
    event_active: bool | None = None
    active_event_count: int | None = None
    event_distance_m: float | None = None
    event_phase: str | None = None
    event_source_coverage: str = "unknown"
    expected_event_attendance: int | None = None
    event_impact_radius_m: float | None = None
    closure_active: bool | None = None
    access_restricted: bool | None = None
    neighboring_available_count: int | None = None
    dependence_status: str = "unidentified"
    correction_rows_collapsed: int = 0


def round_horizon_minutes(exact_horizon_minutes: float) -> int:
    """Round to the nearest ten minutes, with exact halves rounding upward."""
    if isinstance(exact_horizon_minutes, bool) or not isinstance(
        exact_horizon_minutes, int | float
    ):
        raise ValueError("forecast horizon must be a finite number of minutes")
    value = float(exact_horizon_minutes)
    if not math.isfinite(value):
        raise ValueError("forecast horizon must be a finite number of minutes")
    if value < 0 or value > 2880:
        raise ValueError("forecast horizon must be between 0 and 2880 minutes")
    return 10 * math.floor((value + 5) / 10)


def historical_weight(rounded_horizon_minutes: int) -> float:
    """Piecewise-linear research weight for history; only weights are interpolated."""
    if rounded_horizon_minutes < 0 or rounded_horizon_minutes > 2880:
        raise ValueError("rounded horizon must be between 0 and 2880 minutes")
    if rounded_horizon_minutes <= CURRENT_OCCUPANCY_WEIGHT_ANCHORS[0][0]:
        return 1.0 - CURRENT_OCCUPANCY_WEIGHT_ANCHORS[0][1]
    for (left_h, left_w), (right_h, right_w) in zip(
        CURRENT_OCCUPANCY_WEIGHT_ANCHORS,
        CURRENT_OCCUPANCY_WEIGHT_ANCHORS[1:],
        strict=False,
    ):
        if rounded_horizon_minutes <= right_h:
            fraction = (rounded_horizon_minutes - left_h) / (right_h - left_h)
            return 1.0 - (left_w + fraction * (right_w - left_w))
    return 1.0


def observation_from_row(row: dict[str, str]) -> Observation | None:
    """Parse only manifest-declared eligible binary rows from the consolidated export."""
    if row.get("training_eligible", "").lower() != "true":
        return None
    status = row.get("status", "").upper()
    label = row.get("binary_target", "")
    if status not in ELIGIBLE_STATUSES or label not in {"0", "1"}:
        return None
    try:
        observed = datetime.fromisoformat(row["observed_at"])
        fetched = datetime.fromisoformat(row["fetched_at"])
    except (KeyError, ValueError):
        return None
    if observed.tzinfo is None or fetched.tzinfo is None or observed > fetched:
        return None
    return Observation(
        lot_id=row["canonical_lot_id"],
        observed_at=observed.astimezone(UTC),
        fetched_at=fetched.astimezone(UTC),
        status=status,
        available=label == "1",
        training_eligible=True,
    )


def load_training_observations(path: str | Path) -> tuple[list[Observation], str]:
    """Load the consolidated CSV and return eligible observations plus its SHA-256."""
    path = Path(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    observations: list[Observation] = []
    with path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            observation = observation_from_row(row)
            if observation is not None:
                observations.append(observation)
    if not observations:
        raise ValueError("the dataset contains no eligible binary observations")
    return observations, digest


def _valid_rows(rows: Iterable[Observation], lot_id: str, issued_at: datetime) -> list[Observation]:
    """Observations of `lot_id` that may be used at `issued_at`: eligible, with a label, with both
    times known, and fetched no later than the issue time (so the future is never used).
    Duplicates are removed.
    """
    issue = issued_at.astimezone(UTC)
    valid = [
        row
        for row in rows
        if row.lot_id == lot_id
        and row.training_eligible
        and row.available is not None
        and row.status in ELIGIBLE_STATUSES
        and row.observed_at.tzinfo is not None
        and row.fetched_at.tzinfo is not None
        and row.observed_at <= row.fetched_at <= issue
    ]
    return _deduplicate_observations(valid)


def _deduplicate_observations(rows: Iterable[Observation]) -> list[Observation]:
    """Collapse exact duplicates/corrections; discard tied conflicting versions."""
    groups: dict[tuple[str, datetime], list[Observation]] = {}
    for row in rows:
        key = (row.lot_id, row.observed_at.astimezone(UTC))
        groups.setdefault(key, []).append(row)
    selected: list[Observation] = []
    for versions in groups.values():
        latest_at = max(row.fetched_at for row in versions)
        latest_versions = [row for row in versions if row.fetched_at == latest_at]
        labels = {(row.status, row.available) for row in latest_versions}
        if len(labels) == 1:
            selected.append(latest_versions[0])
    return selected


def _dependence_adjusted_ess(records: list[Observation]) -> tuple[float | None, str]:
    """Estimate an AR(1) design effect within uninterrupted ten-minute sessions."""
    ordered = sorted(records, key=lambda row: row.fetched_at)
    if len({row.available for row in ordered}) < 2:
        return None, "unidentified_constant_series"
    pairs: list[tuple[float, float]] = []
    for left, right in zip(ordered, ordered[1:], strict=False):
        gap = (right.fetched_at - left.fetched_at).total_seconds()
        if 0 < gap <= 15 * 60 and left.available is not None and right.available is not None:
            pairs.append((float(left.available), float(right.available)))
    if len(pairs) < 20:
        return None, "unidentified_sparse_series"
    valid_values = [row.available for row in ordered if row.available is not None]
    mean = sum(float(bool(value)) for value in valid_values) / len(valid_values)
    variance = sum((float(bool(value)) - mean) ** 2 for value in valid_values)
    if variance <= 0:
        return None, "unidentified_constant_series"
    rho = sum((x - mean) * (y - mean) for x, y in pairs) / variance
    rho = min(max(rho, 0.0), 0.95)
    pair_fraction = min(1.0, len(pairs) / len(ordered))
    design_effect = 1.0 + (2.0 * pair_fraction * rho / (1.0 - rho))
    ess = len(ordered) / design_effect
    return min(float(len(ordered)), max(1.0, ess)), "estimated_ar1"


def _day_type(day: date) -> str:
    """ "weekend" for Friday and Saturday (the Israeli weekend), otherwise "workday"."""
    return "weekend" if day.weekday() in (4, 5) else "workday"


def _minute_distance(left: int, right: int) -> int:
    """Distance in minutes between two times of day, going around midnight (at most 720)."""
    raw = abs(left - right)
    return min(raw, 1440 - raw)


def _eligible_cohort(
    records: list[Observation],
    arrival_local: datetime,
    target_weekday: int,
    target_day_type: str,
    level: int,
    window: int,
) -> list[Observation]:
    """Select the observations that look like the target time. The level widens the match step by
    step: 1 = same weekday and same 10-minute slot, 2 = same day type and slot, 3 = same day
    type within `window` minutes, 4 = any time of day (but weekend targets only use weekend
    observations).
    """
    selected = []
    target_minute = arrival_local.hour * 60 + arrival_local.minute
    for row in records:
        local = row.observed_at.astimezone(JERUSALEM)
        minute = local.hour * 60 + local.minute
        if level == 1 and (
            local.weekday() != target_weekday or minute // 10 != target_minute // 10
        ):
            continue
        if level == 2 and (
            _day_type(local.date()) != target_day_type or minute // 10 != target_minute // 10
        ):
            continue
        if level == 3 and (
            _day_type(local.date()) != target_day_type
            or _minute_distance(minute, target_minute) > window
        ):
            continue
        if level == 4:
            # Weekend behavior cannot be synthesized from workday-only history.
            if target_day_type == "weekend" and _day_type(local.date()) != "weekend":
                continue
        selected.append(row)
    return selected


def estimate_history(
    rows: Iterable[Observation],
    lot_id: str,
    arrival_at: datetime,
    issued_at: datetime,
    *,
    config: V1Config = DEFAULT_CONFIG,
) -> HistoryEstimate:
    """Estimate historical availability from causal, eligible observations only."""
    if arrival_at.tzinfo is None or issued_at.tzinfo is None:
        raise ValueError("issue and arrival timestamps must be timezone-aware")
    rows = list(rows)
    raw_records = _valid_rows(rows, lot_id, issued_at)
    # Count corrections in the lot's causal data so the audit can report them.
    raw_count = sum(
        1
        for row in rows
        if row.lot_id == lot_id
        and row.training_eligible
        and row.observed_at.tzinfo is not None
        and row.fetched_at.tzinfo is not None
        and row.observed_at <= row.fetched_at <= issued_at.astimezone(UTC)
    )
    records = raw_records
    arrival_local = arrival_at.astimezone(JERUSALEM)
    weekday = arrival_local.weekday()
    day_type = _day_type(arrival_local.date())
    candidates: list[tuple[int, list[Observation]]] = []
    for level in range(1, 5):
        cohort = _eligible_cohort(
            records,
            arrival_local,
            weekday,
            day_type,
            level,
            config.history_time_window_minutes,
        )
        days = {row.observed_at.astimezone(JERUSALEM).date() for row in cohort}
        min_rows = config.min_history_samples
        min_days = config.min_history_days
        if (
            len(cohort) >= min_rows
            and len(days) >= min_days
            and (
                (cohort_ess := _dependence_adjusted_ess(cohort)[0]) is None
                or cohort_ess >= min_rows
                or len(cohort) == 1
            )
        ):
            candidates.append((level, cohort))
            break
    if not candidates:
        reason = (
            "insufficient weekend history; Friday/Saturday is not inferred from workdays"
            if day_type == "weekend"
            else "insufficient eligible historical evidence"
        )
        return HistoryEstimate(
            None,
            0,
            0,
            None,
            None,
            5,
            "manifest_declared_real_gis_training_candidates",
            None,
            ("historical estimate withheld; minimum sample/day thresholds not met",),
            reason,
        )
    level, raw_cohort = candidates[0]
    cohort_map: dict[datetime, Observation] = {}
    for row in rows:
        if (
            row.lot_id == lot_id
            and row.training_eligible
            and row.available is not None
            and row.status in ELIGIBLE_STATUSES
            and row.observed_at.tzinfo is not None
            and row.fetched_at.tzinfo is not None
            and row.observed_at <= row.fetched_at <= issued_at.astimezone(UTC)
            and _eligible_cohort(
                [row], arrival_local, weekday, day_type, level, config.history_time_window_minutes
            )
        ):
            key = row.observed_at.astimezone(UTC)
            if key not in cohort_map or row.fetched_at > cohort_map[key].fetched_at:
                cohort_map[key] = row
    cohort = list(cohort_map.values())
    raw_count = sum(
        1
        for row in rows
        if row.lot_id == lot_id
        and row.training_eligible
        and row.available is not None
        and row.status in ELIGIBLE_STATUSES
        and row.observed_at.tzinfo is not None
        and row.fetched_at.tzinfo is not None
        and row.observed_at <= row.fetched_at <= issued_at.astimezone(UTC)
        and _eligible_cohort(
            [row], arrival_local, weekday, day_type, level, config.history_time_window_minutes
        )
    )
    positive = sum(row.available is True for row in cohort)
    n = len(cohort)
    ess, dependence_status = _dependence_adjusted_ess(cohort)
    if (
        dependence_status in {"unidentified_sparse_series", "unidentified_constant_series"}
        and n == 1
    ):
        ess = 1.0
        dependence_status = "independent_single_observation"
    probability = None
    if ess is not None and ess >= config.min_history_samples:
        prevalence = positive / n
        probability = (prevalence * ess + config.beta_prior_alpha) / (
            ess + config.beta_prior_alpha + config.beta_prior_beta
        )
    evidence_days = {row.observed_at.astimezone(JERUSALEM).date() for row in cohort}
    all_lot_days = {row.observed_at.astimezone(JERUSALEM).date() for row in records}
    latest = max(row.fetched_at for row in cohort)
    coverage = len(evidence_days) / max(len(all_lot_days), 1)
    return HistoryEstimate(
        probability=probability,
        sample_count=n,
        distinct_observation_days=len(evidence_days),
        effective_sample_size=ess,
        historical_coverage=coverage,
        fallback_level=level,
        provenance_class="manifest_declared_real_gis_training_candidates",
        latest_evidence_at=latest,
        limitations=(
            "research-only historical frequency with dependence-adjusted Beta(1,1) smoothing",
            "six local dates across Monday-Thursday; not complete weekday/weekend behavior",
            *(
                ("temporal dependence is unidentified; probability withheld",)
                if probability is None
                else ()
            ),
            *(("broader day/time fallback; not a precise weekday estimate",) if level > 1 else ()),
        ),
        unavailable_reason=(
            "historical temporal dependence is unidentified or effective sample size is below threshold"
            if probability is None
            else None
        ),
        dependence_status=dependence_status,
        dependence_method="lag-1 AR(1) design effect within <=15-minute observation sessions",
        correction_rows_collapsed=max(0, raw_count - len(cohort)),
    )


def _transition_pairs(
    rows: Iterable[Observation], issued_at: datetime, horizon: int, tolerance: int
):
    """Yield pairs (earlier reading, later reading) that are `horizon` minutes apart, within
    `tolerance` seconds. Only readings fetched before `issued_at` are used, and duplicate or
    corrected exports are resolved first, so the pairs never contain future information.
    """
    per_lot: dict[str, list[Observation]] = {}
    for row in rows:
        if (
            row.training_eligible
            and row.available is not None
            and row.status in ELIGIBLE_STATUSES
            and row.observed_at.tzinfo is not None
            and row.fetched_at.tzinfo is not None
            and row.observed_at <= row.fetched_at
            and row.observed_at <= issued_at.astimezone(UTC)
            and row.fetched_at <= issued_at.astimezone(UTC)
        ):
            per_lot.setdefault(row.lot_id, []).append(row)
    seconds = horizon * 60
    for ordered in per_lot.values():
        # Resolve duplicate/corrected exports before forming transitions.
        deduped: dict[datetime, Observation] = {}
        for row in ordered:
            key = row.observed_at.astimezone(UTC)
            if key not in deduped or row.fetched_at > deduped[key].fetched_at:
                deduped[key] = row
        ordered = sorted(deduped.values(), key=lambda row: row.fetched_at)
        timestamps = [row.fetched_at.timestamp() for row in ordered]
        for current_index, current in enumerate(ordered):
            lower = timestamps[current_index] + seconds - tolerance
            upper = timestamps[current_index] + seconds + tolerance
            start_index = bisect_left(timestamps, lower, lo=current_index + 1)
            end_index = bisect_right(timestamps, upper, lo=start_index)
            for target in ordered[start_index:end_index]:
                yield current, target


def estimate_transition(
    rows: Iterable[Observation],
    lot_id: str,
    current_status: str,
    horizon_minutes: int,
    issued_at: datetime,
    *,
    config: V1Config = DEFAULT_CONFIG,
    allow_global_fallback: bool = True,
) -> TransitionEstimate:
    """Estimate conditional transitions using fetch time, not status-change time."""
    status = current_status.upper()
    if status not in ELIGIBLE_STATUSES:
        return TransitionEstimate(
            None, 0, 0, 3, status, horizon_minutes, ("unsupported current state",)
        )
    per_lot = [
        (current, target)
        for current, target in _transition_pairs(
            rows, issued_at, horizon_minutes, config.transition_tolerance_seconds
        )
        if current.lot_id == lot_id and current.status == status
    ]
    lot_days = {current.fetched_at.astimezone(JERUSALEM).date() for current, _ in per_lot}
    if (
        len(per_lot) >= config.min_transition_samples
        and len(lot_days) >= config.min_transition_days
    ):
        pairs = per_lot
        level = 1
        limitations = ("per-lot empirical conditional transition; research-only",)
    elif allow_global_fallback:
        pairs = [
            (current, target)
            for current, target in _transition_pairs(
                rows, issued_at, horizon_minutes, config.transition_tolerance_seconds
            )
            if current.status == status
        ]
        days = {current.fetched_at.astimezone(JERUSALEM).date() for current, _ in pairs}
        if (
            len(pairs) < config.global_transition_samples
            or len(days) < config.global_transition_days
        ):
            return TransitionEstimate(
                None,
                len(per_lot),
                len(lot_days),
                3,
                status,
                horizon_minutes,
                ("insufficient per-lot and broader transition evidence",),
            )
        level = 2
        limitations = ("broader empirical transition for same current status; research-only",)
    else:
        return TransitionEstimate(
            None,
            len(per_lot),
            len(lot_days),
            3,
            status,
            horizon_minutes,
            ("insufficient per-lot transition evidence; cross-lot fallback disabled",),
        )
    target_rows = [target for _, target in pairs]
    ess, dependence_status = _dependence_adjusted_ess(target_rows)
    if ess is None:
        return TransitionEstimate(
            None,
            len(pairs),
            len({c.fetched_at.astimezone(JERUSALEM).date() for c, _ in pairs}),
            level,
            status,
            horizon_minutes,
            ("transition temporal dependence is unidentified; probability withheld",),
            effective_sample_size=ess,
            dependence_status=dependence_status,
        )
    positive = sum(target.available is True for _, target in pairs)
    alpha = config.beta_prior_alpha
    beta = config.beta_prior_beta
    prevalence = positive / len(pairs)
    return TransitionEstimate(
        probability=(prevalence * ess + alpha) / (ess + alpha + beta),
        sample_count=len(pairs),
        distinct_observation_days=len(
            {current.fetched_at.astimezone(JERUSALEM).date() for current, _ in pairs}
        ),
        fallback_level=level,
        source_state=status,
        horizon_minutes=horizon_minutes,
        limitations=limitations,
        effective_sample_size=ess,
        dependence_status=dependence_status,
    )


def predict_v1(
    *,
    historical: HistoryEstimate,
    transition: TransitionEstimate | None,
    issue_at: datetime,
    arrival_at: datetime,
    current_status: str | None,
    current_source: str | None,
    current_observed_at: datetime | None,
    current_fetched_at: datetime | None,
    current_is_stale: bool = False,
    config: V1Config = DEFAULT_CONFIG,
    lot_id: str = "",
    context: dict[str, object] | None = None,
) -> V1Prediction:
    """Combine supported history and fresh current-state transitions without penalties."""
    if issue_at.tzinfo is None or arrival_at.tzinfo is None:
        raise ValueError("issue and arrival timestamps must be timezone-aware")
    issue = issue_at.astimezone(UTC)
    arrival = arrival_at.astimezone(UTC)
    exact = (arrival - issue).total_seconds() / 60
    rounded = round_horizon_minutes(exact)
    limitations = list(historical.limitations)
    current_age = (
        (issue - current_observed_at.astimezone(UTC)).total_seconds()
        if current_observed_at is not None and current_observed_at.tzinfo is not None
        else None
    )
    fetched_age = (
        (issue - current_fetched_at.astimezone(UTC)).total_seconds()
        if current_fetched_at is not None and current_fetched_at.tzinfo is not None
        else None
    )
    timestamps_valid = (
        current_observed_at is not None
        and current_fetched_at is not None
        and current_observed_at.tzinfo is not None
        and current_fetched_at.tzinfo is not None
        and current_observed_at.astimezone(UTC) <= current_fetched_at.astimezone(UTC) <= issue
    )
    fresh_current = (
        current_source in {"live", "cv"}
        and not current_is_stale
        and timestamps_valid
        and fetched_age is not None
        and 0 <= fetched_age <= config.current_max_age_seconds
    )
    current_probability: float | None = None
    current_weight: float | None = None
    history_weight: float | None = None
    probability: float | None = None
    reason = historical.unavailable_reason

    if exact <= 0:
        reason = "current occupancy is a present-state observation, not a validated prediction"
        limitations.append("zero-horizon result reports current state only; probability withheld")
    elif exact < 10:
        reason = "below supported ten-minute observation resolution"
        limitations.append(
            "positive sub-ten-minute horizon abstained; no sub-10-minute precision claimed"
        )
    else:
        configured_current_weight = 1.0 - historical_weight(rounded)
        history_weight = 1.0 - configured_current_weight
        transition_valid = (
            fresh_current
            and transition is not None
            and transition.source_state == (current_status or "").upper()
            and transition.horizon_minutes == rounded
            and transition.probability is not None
            and math.isfinite(transition.probability)
            and 0 <= transition.probability <= 1
            and transition.effective_sample_size is not None
            and transition.effective_sample_size >= config.min_transition_samples
            and transition.effective_sample_size <= transition.sample_count
            and transition.sample_count >= config.min_transition_samples
            and transition.distinct_observation_days >= config.min_transition_days
            and transition.dependence_status == "estimated_ar1"
        )
        if transition_valid:
            assert transition is not None
            assert transition.probability is not None
            current_probability = transition.probability
        if transition_valid and configured_current_weight > 0:
            current_weight = configured_current_weight
        if current_probability is None:
            current_weight = 0.0
            history_weight = 1.0
            if configured_current_weight > 0:
                limitations.append(
                    "current occupancy contribution withheld; history weight renormalized"
                )
        else:
            current_weight = configured_current_weight
        if historical.probability is not None:
            if current_probability is None:
                probability = historical.probability
            else:
                probability = (
                    history_weight * historical.probability + current_weight * current_probability
                )
            reason = None
        elif current_probability is not None and current_weight == 1.0:
            probability = current_probability
            reason = None
        else:
            probability = None
            reason = reason or "eligible historical availability estimate is unavailable"

    if probability is not None and (not math.isfinite(probability) or not 0 <= probability <= 1):
        probability = None
        reason = "model produced an invalid probability"
    if (current_fetched_at is not None or current_observed_at is not None) and not fresh_current:
        limitations.append("current occupancy missing, stale, future-dated, or non-live")
    evidence_volume = historical.sample_count + (transition.sample_count if transition else 0)
    reliability = (
        "research evidence available"
        if probability is not None
        else "insufficient evidence; abstained"
    )
    context = context or {}
    event_active_raw = context.get("event_active")
    active_event_count_raw = context.get("active_event_count")
    event_distance_raw = context.get("event_distance_m")
    event_phase_raw = context.get("event_phase")
    event_source_coverage_raw = context.get("event_source_coverage")
    expected_event_attendance_raw = context.get("expected_event_attendance")
    event_impact_radius_raw = context.get("event_impact_radius_m")
    closure_active_raw = context.get("closure_active")
    access_restricted_raw = context.get("access_restricted")
    neighboring_available_count_raw = context.get("neighboring_available_count")
    return V1Prediction(
        lot_id=lot_id,
        issue_at=issue,
        arrival_at=arrival,
        exact_horizon_minutes=exact,
        rounded_horizon_minutes=rounded,
        historical_probability=historical.probability,
        current_conditional_probability=current_probability,
        historical_weight=history_weight,
        current_occupancy_weight=current_weight,
        base_probability=probability,
        model_version=MODEL_VERSION,
        sample_count=historical.sample_count,
        distinct_observation_days=historical.distinct_observation_days,
        effective_sample_size=historical.effective_sample_size,
        historical_coverage=historical.historical_coverage,
        fallback_level=historical.fallback_level,
        provenance_class=historical.provenance_class,
        evidence_volume=evidence_volume,
        reliability=reliability,
        current_fetched_at=current_fetched_at,
        provider_status_changed_at=current_observed_at,
        current_status=current_status,
        current_state_age_seconds=current_age,
        limitations=tuple(dict.fromkeys(limitations)),
        unavailable_reason=reason,
        event_active=event_active_raw if isinstance(event_active_raw, bool) else None,
        active_event_count=(
            active_event_count_raw
            if isinstance(active_event_count_raw, int)
            and not isinstance(active_event_count_raw, bool)
            else None
        ),
        event_distance_m=(
            float(event_distance_raw)
            if isinstance(event_distance_raw, float | int)
            and not isinstance(event_distance_raw, bool)
            else None
        ),
        event_phase=event_phase_raw if isinstance(event_phase_raw, str) else None,
        event_source_coverage=(
            event_source_coverage_raw if isinstance(event_source_coverage_raw, str) else "unknown"
        ),
        expected_event_attendance=(
            expected_event_attendance_raw
            if isinstance(expected_event_attendance_raw, int)
            and not isinstance(expected_event_attendance_raw, bool)
            else None
        ),
        event_impact_radius_m=(
            float(event_impact_radius_raw)
            if isinstance(event_impact_radius_raw, int | float)
            and not isinstance(event_impact_radius_raw, bool)
            else None
        ),
        closure_active=closure_active_raw if isinstance(closure_active_raw, bool) else None,
        access_restricted=access_restricted_raw
        if isinstance(access_restricted_raw, bool)
        else None,
        neighboring_available_count=(
            neighboring_available_count_raw
            if isinstance(neighboring_available_count_raw, int)
            and not isinstance(neighboring_available_count_raw, bool)
            else None
        ),
        dependence_status=historical.dependence_status,
        correction_rows_collapsed=historical.correction_rows_collapsed,
    )


def model_artifact(observations: list[Observation], dataset_sha256: str) -> dict[str, object]:
    """Create a safe JSON artifact from eligible observations; no pickle/joblib."""
    observations = _deduplicate_observations(observations)
    return {
        "format": "just4park-json-model-v1",
        "model_id": MODEL_ID,
        "model_version": MODEL_VERSION,
        "model_type": "historical-frequency-plus-conditional-transitions",
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_schema_sha256": hashlib.sha256(FEATURE_SCHEMA_VERSION.encode("utf-8")).hexdigest(),
        "config": asdict(DEFAULT_CONFIG),
        "config_sha256": hashlib.sha256(
            json.dumps(asdict(DEFAULT_CONFIG), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "dataset_sha256": dataset_sha256,
        "source_provenance_class": "manifest_declared_real_gis_training_candidates",
        "training_cutoff": max(row.fetched_at for row in observations).isoformat(),
        "eligible_observation_count": len(observations),
        "supported_lots": sorted({row.lot_id for row in observations}),
        "supported_horizons": list(range(10, 2881, 10)),
        "limitations": [
            "internal research use only",
            "historical data covers six local dates, Monday through Thursday",
            "not independently validated for production recommendations",
            "weather excluded; event and closure fields are metadata only",
        ],
        "observations": [
            {
                "lot_id": row.lot_id,
                "observed_at": row.observed_at.isoformat(),
                "fetched_at": row.fetched_at.isoformat(),
                "status": row.status,
                "available": row.available,
            }
            for row in observations
        ],
    }


@dataclass(frozen=True)
class HistoricalParkingModel:
    """Loaded, validated V1 frequency/transition model represented as safe JSON data."""

    observations: tuple[Observation, ...]
    dataset_sha256: str
    model_version: str
    config: V1Config = DEFAULT_CONFIG
    observations_by_lot: dict[str, tuple[Observation, ...]] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        """Index the observations by lot, so a prediction only scans the observations of its own
        lot.
        """
        grouped: dict[str, list[Observation]] = {}
        for row in self.observations:
            grouped.setdefault(row.lot_id, []).append(row)
        object.__setattr__(
            self, "observations_by_lot", {key: tuple(value) for key, value in grouped.items()}
        )

    @classmethod
    def create_artifact(
        cls, observations: list[Observation], dataset_sha256: str
    ) -> dict[str, object]:
        """Build the JSON model artifact from the training observations. Rejects an invalid
        checksum, rows that are not eligible, and rows whose status and label disagree.
        """
        observations = _deduplicate_observations(observations)
        if len(dataset_sha256) != 64 or any(c not in "0123456789abcdef" for c in dataset_sha256):
            raise ValueError("dataset checksum must be a lowercase SHA-256 digest")
        if not observations or any(
            not row.training_eligible
            or row.available is None
            or row.status not in ELIGIBLE_STATUSES
            for row in observations
        ):
            raise ValueError(
                "model artifacts may contain eligible binary training observations only"
            )
        if any(
            (row.status == "FULL" and row.available)
            or (row.status in {"AVAILABLE", "LIMITED"} and not row.available)
            for row in observations
        ):
            raise ValueError("eligible status and binary target conflict")
        return model_artifact(observations, dataset_sha256)

    @classmethod
    def from_artifact(cls, artifact: dict[str, object]) -> HistoricalParkingModel:
        """Load and validate a JSON artifact. Checks the format, model and feature versions, both
        checksums, the configuration values and every observation, and raises ValueError on any
        mismatch. Nothing is unpickled, so a bad file cannot run code.
        """
        if artifact.get("format") != "just4park-json-model-v1":
            raise ValueError("unsupported model artifact format")
        if artifact.get("model_id") != MODEL_ID or artifact.get("model_version") not in {
            "1.0.0",
            MODEL_VERSION,
        }:
            raise ValueError("unsupported model version")
        if artifact.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
            raise ValueError("incompatible feature schema")
        expected_schema_sha = hashlib.sha256(FEATURE_SCHEMA_VERSION.encode("utf-8")).hexdigest()
        if artifact.get("feature_schema_sha256") != expected_schema_sha:
            raise ValueError("feature schema checksum mismatch")
        config_data = artifact.get("config")
        if not isinstance(config_data, dict):
            raise ValueError("model configuration is missing")
        config_sha = hashlib.sha256(
            json.dumps(config_data, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        if artifact.get("config_sha256") != config_sha:
            raise ValueError("model configuration checksum mismatch")
        try:
            config = V1Config(**config_data)
        except (TypeError, ValueError) as exc:
            raise ValueError("model configuration is incompatible") from exc
        if (
            config.min_history_samples < 1
            or config.min_history_days < 1
            or config.min_transition_samples < 1
            or config.min_transition_days < 1
            or config.global_transition_samples < 1
            or config.global_transition_days < 1
            or config.transition_tolerance_seconds < 0
            or config.current_max_age_seconds < 0
            or config.beta_prior_alpha <= 0
            or config.beta_prior_beta <= 0
            or not math.isfinite(config.beta_prior_alpha)
            or not math.isfinite(config.beta_prior_beta)
        ):
            raise ValueError("model configuration contains invalid values")
        dataset_sha256 = artifact.get("dataset_sha256")
        if (
            not isinstance(dataset_sha256, str)
            or len(dataset_sha256) != 64
            or any(c not in "0123456789abcdef" for c in dataset_sha256)
        ):
            raise ValueError("invalid training dataset checksum")
        serialized = artifact.get("observations")
        if not isinstance(serialized, list) or not serialized:
            raise ValueError("model artifact has no eligible observations")
        observations: list[Observation] = []
        for row in serialized:
            if not isinstance(row, dict):
                raise ValueError("invalid model observation")
            try:
                lot_id = row["lot_id"]
                observed_at = datetime.fromisoformat(row["observed_at"])
                fetched_at = datetime.fromisoformat(row["fetched_at"])
                status = row["status"]
                available = row["available"]
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("invalid model observation") from exc
            if (
                not isinstance(lot_id, str)
                or not lot_id
                or not isinstance(status, str)
                or status not in ELIGIBLE_STATUSES
                or not isinstance(available, bool)
                or observed_at.tzinfo is None
                or fetched_at.tzinfo is None
                or observed_at > fetched_at
                or (status == "FULL" and available)
                or (status in {"AVAILABLE", "LIMITED"} and not available)
            ):
                raise ValueError("invalid model observation or target label")
            observations.append(
                Observation(
                    lot_id,
                    observed_at.astimezone(UTC),
                    fetched_at.astimezone(UTC),
                    status,
                    available,
                    True,
                )
            )
        return cls(tuple(observations), dataset_sha256, MODEL_VERSION, config)

    def predict(
        self,
        *,
        lot_id: str,
        issue_at: datetime,
        arrival_at: datetime,
        current_status: str | None,
        current_source: str | None,
        current_observed_at: datetime | None,
        current_fetched_at: datetime | None,
        current_is_stale: bool = False,
        context: dict[str, object] | None = None,
    ) -> V1Prediction:
        """Predict availability of `lot_id` at `arrival_at`, as of `issue_at`. Combines the
        historical estimate with a transition estimate from the current status (when it is known
        and the arrival is in the future) and returns a V1Prediction.
        """
        lot_observations = self.observations_by_lot.get(lot_id, ())
        history = estimate_history(
            lot_observations, lot_id, arrival_at, issue_at, config=self.config
        )
        horizon = round_horizon_minutes((arrival_at - issue_at).total_seconds() / 60)
        transition = (
            estimate_transition(
                lot_observations,
                lot_id,
                current_status or "",
                horizon,
                issue_at,
                config=self.config,
                allow_global_fallback=False,
            )
            if horizon > 0 and current_status is not None
            else None
        )
        return predict_v1(
            historical=history,
            transition=transition,
            issue_at=issue_at,
            arrival_at=arrival_at,
            current_status=current_status,
            current_source=current_source,
            current_observed_at=current_observed_at,
            current_fetched_at=current_fetched_at,
            current_is_stale=current_is_stale,
            config=self.config,
            lot_id=lot_id,
            context=context,
        )
