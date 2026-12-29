"""Smart parking ranking V2 — journey time, verified price, missing-data policies.

Weights are intentionally experimental and have not been empirically optimized.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import NamedTuple

from services.shared.models import LotStatus

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

VERSION = "2.0.0-experimental"

# Weights must sum to 1.0 (validated at import time).
# Rationale: availability is safest signal (data is live/fast); journey time
# and price are user-facing costs; distance is last-resort tiebreaker.
W_AVAILABILITY = 0.30
W_PRICE = 0.25
W_DRIVE_TIME = 0.20
W_WALK_TIME = 0.15
W_DISTANCE = 0.10

_WEIGHTS = (W_AVAILABILITY, W_PRICE, W_DRIVE_TIME, W_WALK_TIME, W_DISTANCE)
assert math.isclose(sum(_WEIGHTS), 1.0, abs_tol=1e-9), f"Weights do not sum to 1: {sum(_WEIGHTS)}"

# ---------------------------------------------------------------------------
# Status → base availability
# ---------------------------------------------------------------------------

STATUS_AVAILABILITY: dict[LotStatus, float] = {
    LotStatus.AVAILABLE: 0.9,
    LotStatus.LIMITED: 0.5,
    LotStatus.FULL: 0.05,
    LotStatus.CLOSED: 0.0,
    LotStatus.UNKNOWN: 0.3,
}

# A stale reading is discounted by this factor.
STALE_CONFIDENCE_FACTOR = 0.5

# A forecast reading (not live) gets an additional confidence discount.
FORECAST_CONFIDENCE_FACTOR = 0.8

# When a figure is missing, use a neutral mid-point (0.5) rather than
# the best (0.0 cost) or the worst (1.0 distance) — avoids both
# unfairly promoting candidates with no data and unfairly penalizing them.
MISSING_SCORE = 0.5

# Reference maxima for normalisation (city-level calibration).
MAX_DRIVE_SECONDS = 1800  # 30 min — anything longer is undesirable
MAX_WALK_METERS = 1000  # about 15 min on foot — typical urban pedestrian comfort zone
MAX_PRICE_AGOROT = 10_000  # 100 ILS — conservative daily max for normalization

# ---------------------------------------------------------------------------
# Candidate input
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CandidateV2:
    """A lot being considered by search v2, with everything the ranking needs: status, confidence,
    freshness and source of the availability, distance, driving and walking times, parking cost
    and its status, and an optional approved availability probability.
    """

    lot_id: str
    status: LotStatus
    confidence: float
    is_stale: bool
    source: str  # "live", "forecast", "sample", "none"
    freshness_minutes: float | None
    distance_m: float

    # Route durations — None means provider was unavailable or not called.
    drive_seconds: int | None = None
    walk_seconds: int | None = None
    walk_distance_m: float | None = None
    walk_geometry: list[tuple[float, float]] | None = None

    # Total parking cost — estimates remain separately labeled from exact prices.
    total_cost_agorot: int | None = None
    cost_status: str = "unavailable"  # "exact" | "estimated" | "unavailable"
    # Only a release-gate-approved model probability may override the live status score.
    availability_probability: float | None = None


@dataclass
class ScoredCandidate:
    """A candidate with its total score (0 to 1) and the parts it was built from (availability,
    price, driving, walking, distance), plus the reasons, missing data and limitations to show
    the user.
    """

    candidate: CandidateV2
    score: float
    availability_score: float
    price_score: float
    drive_score: float
    walk_score: float
    distance_score: float
    reasons: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Hard constraints
# ---------------------------------------------------------------------------


class HardConstraintResult(NamedTuple):
    """Result of applying hard constraints: the candidates that passed, and the removed ones with
    the reason for each.
    """

    passed: list[CandidateV2]
    removed: list[tuple[CandidateV2, str]]  # (candidate, reason)


def apply_hard_constraints(
    candidates: list[CandidateV2],
    *,
    max_total_agorot: int | None = None,
    exclude_closed: bool = True,
) -> HardConstraintResult:
    """Remove the candidates that break a hard rule of the user.

    Closed lots are removed (unless told otherwise). If the user set a maximum price, a lot is
    removed when its price is unknown or higher than the maximum. An estimated price can pass the
    budget (it is shown as an estimate); an unknown price never passes. Returns the lots that
    passed, and the removed lots with the reason for each.
    """
    passed: list[CandidateV2] = []
    removed: list[tuple[CandidateV2, str]] = []
    for c in candidates:
        if exclude_closed and c.status == LotStatus.CLOSED:
            removed.append((c, "lot is closed"))
            continue
        if max_total_agorot is not None:
            if (
                c.cost_status not in {"exact", "estimated"}
                or c.total_cost_agorot is None
                or c.total_cost_agorot < 0
            ):
                removed.append((c, "verified total price unavailable for budget constraint"))
                continue
            if c.total_cost_agorot > max_total_agorot:
                removed.append((c, f"exceeds budget ({c.total_cost_agorot} > {max_total_agorot})"))
                continue
        passed.append(c)
    return HardConstraintResult(passed=passed, removed=removed)


def apply_max_walking_distance(
    candidates: list[CandidateV2], max_distance_m: int | None
) -> HardConstraintResult:
    """Filter by walking distance: the route distance, else the straight line.

    A missing or invalid distance never counts as zero; such a lot is removed.
    """
    if max_distance_m is None:
        return HardConstraintResult(passed=list(candidates), removed=[])
    passed: list[CandidateV2] = []
    removed: list[tuple[CandidateV2, str]] = []
    for candidate in candidates:
        distance = walking_distance_m(candidate)
        if distance is None:
            removed.append((candidate, "walking distance unavailable"))
        elif distance > max_distance_m:
            removed.append((candidate, "exceeds maximum walking distance"))
        else:
            passed.append(candidate)
    return HardConstraintResult(passed=passed, removed=removed)


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def _availability_score(c: CandidateV2) -> float:
    """Availability part of the score. An approved model probability is used as is. Otherwise it is
    the status base value times the confidence, which is reduced for a stale reading and for a
    forecast.
    """
    if c.availability_probability is not None:
        return min(1.0, max(0.0, c.availability_probability))
    base = STATUS_AVAILABILITY[c.status]
    conf = c.confidence
    if c.is_stale:
        conf *= STALE_CONFIDENCE_FACTOR
    if c.source == "forecast":
        conf *= FORECAST_CONFIDENCE_FACTOR
    return base * conf


def availability_tier(c: CandidateV2) -> int:
    """Put a candidate in a group (tier 0-7) that depends on how good its availability evidence is.
    Lower is better.

      0 = trusted forecast above 50%
      1 = fresh live reading (up to 10 minutes old) says AVAILABLE
      2 = fresh live reading says LIMITED
      3 = forecast exactly 50%
      4 = no good evidence
      5 = forecast below 50%
      6 = fresh live reading says FULL
      7 = closed

    The final order uses this group first, and the score only decides inside a group. So a lot with
    fresh live evidence beats a cheaper lot with no evidence.
    """
    fresh_live = (
        c.source == "live"
        and not c.is_stale
        and c.confidence > 0
        and c.freshness_minutes is not None
        and math.isfinite(c.freshness_minutes)
        and 0 <= c.freshness_minutes <= 10
    )
    if c.availability_probability is not None and math.isfinite(c.availability_probability):
        probability = min(1.0, max(0.0, c.availability_probability))
        if probability > 0.5:
            return 0
        if probability < 0.5:
            return 5
        return 3
    if c.status == LotStatus.CLOSED:
        return 7
    if fresh_live and c.status == LotStatus.AVAILABLE:
        return 1
    if fresh_live and c.status == LotStatus.LIMITED:
        return 2
    if fresh_live and c.status == LotStatus.FULL:
        return 6
    return 4


def _price_score(c: CandidateV2) -> tuple[float, str | None]:
    """Price part of the score: 1 for a free stay, going down to 0 at 100 shekels.

    Only an exact price is scored. If the price is unknown or only an estimate, the score is the
    neutral 0.5 with a note "verified price unavailable". Returns (score, note).
    """
    if c.total_cost_agorot is None or c.cost_status != "exact":
        return MISSING_SCORE, "verified price unavailable"
    # Normalize: cost=0 → score=1 (cheapest), cost>=MAX → score~=0.
    norm = min(c.total_cost_agorot / MAX_PRICE_AGOROT, 1.0)
    return 1.0 - norm, None


def _drive_score(c: CandidateV2) -> tuple[float, str | None]:
    """Driving part of the score: shorter driving is better, scaled against a 30-minute maximum.
    Returns a neutral score and a note when the driving time is unavailable.
    """
    if c.drive_seconds is None:
        return MISSING_SCORE, "driving duration unavailable"
    norm = min(c.drive_seconds / MAX_DRIVE_SECONDS, 1.0)
    return 1.0 - norm, None


def walking_distance_m(c: CandidateV2) -> float | None:
    """Walking distance: the routed distance when known, else the straight-line distance.

    Walking time is deliberately not used: distance is enough to rank and filter lots, and it
    stays available when routing is off or failed. The straight line understates a real walk.
    """
    for value in (c.walk_distance_m, c.distance_m):
        if value is not None and math.isfinite(value) and value >= 0:
            return value
    return None


def _walk_score(c: CandidateV2) -> tuple[float, str | None]:
    """Walking part of the score: a shorter walk is better, scaled against a 1000 m maximum.
    Returns a neutral score and a note when the walking distance is unavailable.
    """
    distance = walking_distance_m(c)
    if distance is None:
        return MISSING_SCORE, "walking distance unavailable"
    return 1.0 - min(distance / MAX_WALK_METERS, 1.0), None


def _distance_score(c: CandidateV2, radius_m: float) -> float:
    """Straight-line distance part of the score: 1 at the destination, falling to 0 at the search
    radius.
    """
    return 1.0 - min(c.distance_m / max(radius_m, 1.0), 1.0)


def score_candidate(c: CandidateV2, radius_m: float = 1000.0) -> ScoredCandidate:
    """Score a candidate as a weighted sum of availability (30%), price (25%), driving time (20%),
    walking distance (15%) and straight-line distance (10%), and collect the reasons, missing
    data and limitations that explain it. A missing part gets the neutral score 0.5. The weights
    are experimental. The final order also depends on the evidence tier (see `rank`).
    """
    avail = _availability_score(c)
    price, price_missing = _price_score(c)
    drive, drive_missing = _drive_score(c)
    walk, walk_missing = _walk_score(c)
    dist = _distance_score(c, radius_m)

    total = (
        W_AVAILABILITY * avail
        + W_PRICE * price
        + W_DRIVE_TIME * drive
        + W_WALK_TIME * walk
        + W_DISTANCE * dist
    )

    missing = [m for m in [price_missing, drive_missing, walk_missing] if m]
    reasons: list[str] = []
    limitations: list[str] = []

    if c.is_stale:
        limitations.append("availability data is stale")
    if c.source == "forecast":
        limitations.append("availability is a forecast, not a live reading")
    if c.source == "sample":
        limitations.append("availability is sample data")
    if c.status == LotStatus.AVAILABLE and not c.is_stale:
        reasons.append("currently available")
    if c.total_cost_agorot is not None and c.cost_status == "exact":
        ils = c.total_cost_agorot / 100
        reasons.append(f"total cost ₪{ils:.0f}")
    if c.drive_seconds is not None:
        reasons.append(f"{c.drive_seconds // 60} min drive")
    walk_m = walking_distance_m(c)
    if walk_m is not None:
        reasons.append(f"{round(walk_m / 10) * 10} m walk")

    return ScoredCandidate(
        candidate=c,
        score=round(total, 4),
        availability_score=round(avail, 4),
        price_score=round(price, 4),
        drive_score=round(drive, 4),
        walk_score=round(walk, 4),
        distance_score=round(dist, 4),
        reasons=reasons,
        missing=missing,
        limitations=limitations,
    )


def rank(candidates: list[CandidateV2], radius_m: float = 1000.0) -> list[ScoredCandidate]:
    """Score all candidates and return them best-first. The order is by evidence tier first (a
    trusted forecast above 50%, then a fresh live reading, and so on; closed lots last), then by
    the score within the tier, then fresher data, then the shorter distance, then the lot id.
    """
    scored = [score_candidate(c, radius_m) for c in candidates]
    return sorted(
        scored,
        key=lambda s: (
            availability_tier(s.candidate),
            -s.score,
            s.candidate.freshness_minutes or 1e9,
            s.candidate.distance_m,
            s.candidate.lot_id,
        ),
    )
