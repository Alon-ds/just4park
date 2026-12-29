"""Customer-facing categorical fallback layered on top of the research model.

This module never creates a probability.  It only returns a labelled status and
its evidence provenance when the strict model abstains.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from services.shared.models import LotStatus


@dataclass(frozen=True)
class SmartFallback:
    """An estimate of the current status of a lot when there is no live reading: the status, its
    source and type, the time of the evidence, whether it is research-only, and the reason.
    """

    status: LotStatus
    source: str
    estimate_type: str
    evidence_timestamp: datetime | None
    research_only: bool = True
    reason: str | None = None


def choose_fallback(
    *,
    status: LotStatus | None,
    issue_at: datetime,
    target_at: datetime,
    observed_at: datetime | None,
    fetched_at: datetime | None,
    is_stale: bool,
    max_fresh_minutes: float = 10.0,
    historical_status: LotStatus | None = None,
    historical_observed_at: datetime | None = None,
    historical_probability: float | None = None,
    historical_synthetic: bool = False,
) -> SmartFallback:
    """Choose a simple, careful status estimate for when the forecast model gives no answer.

    It tries these in order and uses the first that applies:

      1. The lot is closed -> CLOSED.
      2. The target is 0-30 minutes ahead and the current reading is fresh (up to 10 minutes) -> keep the current status.
      3. There is a status from history -> use it (marked synthetic if it is demo data).
      4. There is only a historical probability -> 0.6 or more is AVAILABLE, 0.25 or more is LIMITED, otherwise FULL.
      5. There is an older status -> use it, with the reason "stale or non-causal".
      6. Nothing -> UNKNOWN.
    """
    # Evidence read from JSON carries plain strings; callers rely on LotStatus members.
    if historical_status is not None and not isinstance(historical_status, LotStatus):
        try:
            historical_status = LotStatus(str(historical_status))
        except ValueError:
            historical_status = None
    horizon = (target_at - issue_at).total_seconds() / 60
    valid_times = (
        observed_at is not None
        and fetched_at is not None
        and observed_at <= fetched_at <= issue_at
        and (issue_at - fetched_at).total_seconds() / 60 <= max_fresh_minutes
        and not is_stale
    )
    if status == LotStatus.CLOSED:
        return SmartFallback(
            LotStatus.CLOSED, "current_persistence", "closed_access_restriction", observed_at
        )
    if (
        0 <= horizon <= 30
        and valid_times
        and status
        in {
            LotStatus.AVAILABLE,
            LotStatus.LIMITED,
            LotStatus.FULL,
        }
    ):
        return SmartFallback(status, "current_persistence", "categorical_persistence", observed_at)
    if historical_status in {LotStatus.AVAILABLE, LotStatus.LIMITED, LotStatus.FULL}:
        if historical_synthetic:
            return SmartFallback(
                historical_status,
                "synthetic_history",
                "synthetic_estimate",
                historical_observed_at,
            )
        return SmartFallback(
            historical_status,
            "lot_history",
            "descriptive_historical_heuristic",
            historical_observed_at,
        )
    if historical_probability is not None and 0 <= historical_probability <= 1:
        historical_status = (
            LotStatus.AVAILABLE
            if historical_probability >= 0.6
            else LotStatus.LIMITED
            if historical_probability >= 0.25
            else LotStatus.FULL
        )
        return SmartFallback(
            historical_status,
            "lot_history",
            "descriptive_historical_heuristic",
            historical_observed_at,
        )
    if (
        status in {LotStatus.AVAILABLE, LotStatus.LIMITED, LotStatus.FULL}
        and observed_at is not None
    ):
        return SmartFallback(
            status,
            "last_known",
            "last_known_status",
            observed_at,
            reason="current evidence is stale or non-causal",
        )
    return SmartFallback(
        LotStatus.UNKNOWN,
        "no_evidence",
        "neutral_no_evidence",
        None,
        reason="no usable availability evidence",
    )
