"""Unit tests for the V2 smart ranking engine — RANK-017 through RANK-020."""

from typing import TypedDict

from services.public_lots_service.services.ranking_v2 import (
    CandidateV2,
    apply_hard_constraints,
    rank,
    score_candidate,
)
from services.shared.models import LotStatus

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class CandidateStatusOptions(TypedDict):
    status: LotStatus
    confidence: float
    is_stale: bool
    source: str


AVAILABLE: CandidateStatusOptions = dict(
    status=LotStatus.AVAILABLE, confidence=1.0, is_stale=False, source="live"
)
LIMITED: CandidateStatusOptions = dict(
    status=LotStatus.LIMITED, confidence=1.0, is_stale=False, source="live"
)
FULL: CandidateStatusOptions = dict(
    status=LotStatus.FULL, confidence=1.0, is_stale=False, source="live"
)
CLOSED: CandidateStatusOptions = dict(
    status=LotStatus.CLOSED, confidence=1.0, is_stale=False, source="live"
)
UNKNOWN: CandidateStatusOptions = dict(
    status=LotStatus.UNKNOWN, confidence=0.5, is_stale=False, source="live"
)


def make(
    lot_id: str = "l1",
    distance_m: float = 500.0,
    status: LotStatus = LotStatus.AVAILABLE,
    confidence: float = 1.0,
    is_stale: bool = False,
    source: str = "live",
    drive_seconds: int | None = None,
    walk_seconds: int | None = None,
    walk_distance_m: float | None = None,
    total_cost_agorot: int | None = None,
    cost_status: str = "unavailable",
    availability_probability: float | None = None,
) -> CandidateV2:
    return CandidateV2(
        lot_id=lot_id,
        freshness_minutes=5.0,
        distance_m=distance_m,
        status=status,
        confidence=confidence,
        is_stale=is_stale,
        source=source,
        drive_seconds=drive_seconds,
        walk_seconds=walk_seconds,
        walk_distance_m=walk_distance_m,
        total_cost_agorot=total_cost_agorot,
        cost_status=cost_status,
        availability_probability=availability_probability,
    )


# ---------------------------------------------------------------------------
# RANK-018 — weight sum
# ---------------------------------------------------------------------------


def test_weights_sum_to_one() -> None:
    import math

    from services.public_lots_service.services.ranking_v2 import _WEIGHTS

    assert math.isclose(sum(_WEIGHTS), 1.0, abs_tol=1e-9)


# ---------------------------------------------------------------------------
# RANK-007 — hard constraints
# ---------------------------------------------------------------------------


def test_closed_lot_is_removed_by_default() -> None:
    candidates = [make("open"), make("closed", **CLOSED)]
    result = apply_hard_constraints(candidates)

    assert len(result.passed) == 1
    assert result.passed[0].lot_id == "open"
    assert any("closed" in r for _, r in result.removed)


def test_budget_removes_too_expensive_candidate() -> None:
    cheap = make("cheap", total_cost_agorot=1000, cost_status="exact")
    expensive = make("expensive", total_cost_agorot=5000, cost_status="exact")

    result = apply_hard_constraints([cheap, expensive], max_total_agorot=2000)

    assert [c.lot_id for c in result.passed] == ["cheap"]
    assert any("exceeds budget" in r for _, r in result.removed)


def test_estimates_participate_in_budget_only_at_or_below_limit() -> None:
    within = make("estimate_within", total_cost_agorot=2000, cost_status="estimated")
    over = make("estimate_over", total_cost_agorot=2001, cost_status="estimated")
    result = apply_hard_constraints([within, over], max_total_agorot=2000)
    assert [candidate.lot_id for candidate in result.passed] == ["estimate_within"]
    assert any(candidate.lot_id == "estimate_over" for candidate, _ in result.removed)


def test_unknown_price_is_removed_by_budget_constraint() -> None:
    no_price = make("no_price", total_cost_agorot=None, cost_status="unavailable")

    result = apply_hard_constraints([no_price], max_total_agorot=500)

    assert no_price not in result.passed
    assert "verified total price unavailable" in result.removed[0][1]


def test_zero_budget_requires_exact_free_price() -> None:
    free = make("free", total_cost_agorot=0, cost_status="exact")
    unknown = make("unknown", total_cost_agorot=None, cost_status="unavailable")
    result = apply_hard_constraints([free, unknown], max_total_agorot=0)
    assert [c.lot_id for c in result.passed] == ["free"]


def test_negative_price_is_removed_by_budget_constraint() -> None:
    result = apply_hard_constraints(
        [make("negative", total_cost_agorot=-1, cost_status="exact")],
        max_total_agorot=100,
    )
    assert not result.passed


# ---------------------------------------------------------------------------
# RANK-019 — missing-data policies
# ---------------------------------------------------------------------------


def test_missing_drive_time_scores_neutral_not_best() -> None:
    has_route = make("routed", drive_seconds=300)
    no_route = make("no_route", drive_seconds=None)

    scored_routed = score_candidate(has_route)
    scored_no_route = score_candidate(no_route)

    # A 5-min drive is better than neutral, so routed should score higher on drive
    assert scored_routed.drive_score > scored_no_route.drive_score
    # Neutral is 0.5 — not 1.0 (best)
    assert scored_no_route.drive_score == 0.5


def test_missing_price_scores_neutral() -> None:
    has_price = make("priced", total_cost_agorot=200, cost_status="exact")
    no_price = make("no_price", total_cost_agorot=None, cost_status="unavailable")

    assert score_candidate(has_price).price_score > 0.5  # cheap → above neutral
    assert score_candidate(no_price).price_score == 0.5  # neutral


def test_walk_score_uses_walking_distance_not_walking_time() -> None:
    near = score_candidate(make("near", walk_seconds=900, walk_distance_m=100.0))
    far = score_candidate(make("far", walk_seconds=60, walk_distance_m=900.0))
    assert near.walk_score > far.walk_score


def test_walk_score_falls_back_to_straight_line_distance_and_is_never_missing() -> None:
    near = score_candidate(make("near", distance_m=100.0))
    far = score_candidate(make("far", distance_m=900.0))
    assert near.walk_score > far.walk_score
    assert not any("walking" in m for m in near.missing)


def test_max_walking_distance_uses_straight_line_when_no_route_distance() -> None:
    from services.public_lots_service.services.ranking_v2 import apply_max_walking_distance

    inside = make("inside", distance_m=300.0)
    outside = make("outside", distance_m=700.0)
    routed = make("routed", distance_m=100.0, walk_distance_m=900.0)
    result = apply_max_walking_distance([inside, outside, routed], 500)
    assert [c.lot_id for c in result.passed] == ["inside"]
    assert {c.lot_id for c, _ in result.removed} == {"outside", "routed"}


# ---------------------------------------------------------------------------
# RANK-015 — availability evidence
# ---------------------------------------------------------------------------


def test_stale_reading_lowers_availability_score() -> None:
    fresh = make("fresh", is_stale=False, confidence=1.0)
    stale = make("stale", is_stale=True, confidence=1.0)

    assert score_candidate(fresh).availability_score > score_candidate(stale).availability_score


def test_forecast_source_lowers_availability_score() -> None:
    live = make("live", source="live", confidence=1.0)
    forecast = make("fcst", source="forecast", confidence=1.0)

    assert score_candidate(live).availability_score > score_candidate(forecast).availability_score


def test_closed_lot_scores_zero_availability() -> None:
    sc = score_candidate(make("closed", **CLOSED))
    assert sc.availability_score == 0.0


def test_validated_forecast_probability_replaces_current_availability_score() -> None:
    current_available = make("a", status=LotStatus.AVAILABLE, availability_probability=0.0)
    current_full = make("b", status=LotStatus.FULL, availability_probability=0.9)

    assert score_candidate(current_available).availability_score == 0.0
    assert score_candidate(current_full).availability_score == 0.9


def test_unvalidated_forecast_does_not_replace_current_availability_score() -> None:
    current_available = make("a", status=LotStatus.AVAILABLE, availability_probability=None)

    assert score_candidate(current_available).availability_score == 0.9


# ---------------------------------------------------------------------------
# RANK-017 — ranking order
# ---------------------------------------------------------------------------


def test_available_beats_limited_beats_full() -> None:
    avail = make("a", **AVAILABLE)
    limited = make("b", **LIMITED)
    full = make("c", **FULL)

    result = rank([full, limited, avail])

    assert [s.candidate.lot_id for s in result] == ["a", "b", "c"]


def test_closed_sorts_last_regardless_of_other_scores() -> None:
    closed = make("closed", **CLOSED, distance_m=1.0)  # closest
    available = make("avail", **AVAILABLE, distance_m=999.0)  # furthest

    result = rank([closed, available])

    assert result[0].candidate.lot_id == "avail"
    assert result[-1].candidate.lot_id == "closed"


def test_rank_is_deterministic() -> None:
    candidates = [make(str(i), distance_m=float(i * 100)) for i in range(5)]
    assert rank(candidates) == rank(candidates)


def test_cheaper_lot_ranks_ahead_of_pricier_when_equal_otherwise() -> None:
    cheap = make("cheap", total_cost_agorot=500, cost_status="exact")
    pricey = make("pricey", total_cost_agorot=4000, cost_status="exact")

    result = rank([pricey, cheap])

    assert result[0].candidate.lot_id == "cheap"


def test_fresh_current_available_precedes_unknown_despite_composite_score():
    available = make("available", distance_m=900, status=LotStatus.AVAILABLE)
    unknown = make("unknown", distance_m=10, status=LotStatus.UNKNOWN, confidence=1, source="none")
    assert [x.candidate.lot_id for x in rank([unknown, available])] == ["available", "unknown"]


def test_validated_favorable_forecast_precedes_unknown():
    favorable = make("future", status=LotStatus.UNKNOWN, availability_probability=0.7)
    unknown = make("unknown", status=LotStatus.UNKNOWN)
    assert [x.candidate.lot_id for x in rank([unknown, favorable])] == ["future", "unknown"]


def test_validated_unfavorable_forecast_cannot_be_rescued_by_current_available():
    unfavorable = make("forecast-full", availability_probability=0.4)
    current = make("current-open", status=LotStatus.AVAILABLE)
    assert [x.candidate.lot_id for x in rank([current, unfavorable])] == [
        "current-open",
        "forecast-full",
    ]


def test_stale_available_is_not_in_fresh_available_tier():
    stale = make("stale", status=LotStatus.AVAILABLE, is_stale=True)
    from services.public_lots_service.services.ranking_v2 import availability_tier

    assert availability_tier(stale) == 4


def test_unfavorable_validated_forecast_has_priority_over_current_status():
    forecast_unavailable = make("forecast", status=LotStatus.FULL, availability_probability=0.4)
    from services.public_lots_service.services.ranking_v2 import availability_tier

    assert availability_tier(forecast_unavailable) == 5


# ---------------------------------------------------------------------------
# RANK-020 — explanations
# ---------------------------------------------------------------------------


def test_ranked_candidate_includes_reasons() -> None:
    c = make("x", drive_seconds=300, distance_m=250.0, total_cost_agorot=1500, cost_status="exact")
    sc = score_candidate(c)

    assert any("drive" in r for r in sc.reasons)
    assert any("walk" in r for r in sc.reasons)
    assert any("cost" in r or "₪" in r for r in sc.reasons)


def test_ranked_candidate_reports_missing_fields() -> None:
    c = make("y", drive_seconds=None, walk_seconds=None, total_cost_agorot=None)
    sc = score_candidate(c)

    assert len(sc.missing) == 2  # price and drive; walking distance always has the straight line


def test_stale_produces_limitation_note() -> None:
    sc = score_candidate(make("stale", is_stale=True))
    assert any("stale" in lim for lim in sc.limitations)
