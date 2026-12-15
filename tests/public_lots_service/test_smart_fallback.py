from datetime import UTC, datetime, timedelta

import pytest

from services.public_lots_service.services.smart_fallback import choose_fallback
from services.shared.models import LotStatus

ISSUE = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize("minutes", [0, 3, 5, 6, 10, 15, 20, 29, 30])
@pytest.mark.parametrize("status", [LotStatus.AVAILABLE, LotStatus.LIMITED, LotStatus.FULL])
def test_fresh_persistence_is_categorical_through_thirty_minutes(minutes, status):
    result = choose_fallback(
        status=status,
        issue_at=ISSUE,
        target_at=ISSUE + timedelta(minutes=minutes),
        observed_at=ISSUE - timedelta(minutes=2),
        fetched_at=ISSUE - timedelta(minutes=1),
        is_stale=False,
    )
    assert result.status == status
    assert result.source == "current_persistence"
    assert result.estimate_type == "categorical_persistence"


@pytest.mark.parametrize("minutes", [31, 45, 60, 120, 180])
def test_long_horizon_does_not_use_fresh_persistence(minutes):
    result = choose_fallback(
        status=LotStatus.AVAILABLE,
        issue_at=ISSUE,
        target_at=ISSUE + timedelta(minutes=minutes),
        observed_at=ISSUE - timedelta(minutes=2),
        fetched_at=ISSUE - timedelta(minutes=1),
        is_stale=False,
    )
    assert result.source == "last_known"
    assert result.status == LotStatus.AVAILABLE


def test_stale_future_missing_and_closed_evidence_fail_safe():
    stale = choose_fallback(
        status=LotStatus.AVAILABLE,
        issue_at=ISSUE,
        target_at=ISSUE + timedelta(minutes=6),
        observed_at=ISSUE - timedelta(minutes=2),
        fetched_at=ISSUE - timedelta(minutes=1),
        is_stale=True,
    )
    future = choose_fallback(
        status=LotStatus.AVAILABLE,
        issue_at=ISSUE,
        target_at=ISSUE + timedelta(minutes=6),
        observed_at=ISSUE + timedelta(minutes=1),
        fetched_at=ISSUE + timedelta(minutes=2),
        is_stale=False,
    )
    missing = choose_fallback(
        status=None,
        issue_at=ISSUE,
        target_at=ISSUE + timedelta(minutes=6),
        observed_at=None,
        fetched_at=None,
        is_stale=False,
    )
    closed = choose_fallback(
        status=LotStatus.CLOSED,
        issue_at=ISSUE,
        target_at=ISSUE + timedelta(minutes=6),
        observed_at=ISSUE - timedelta(minutes=2),
        fetched_at=ISSUE - timedelta(minutes=1),
        is_stale=False,
    )
    assert stale.source == future.source == "no_evidence" or stale.source == "last_known"
    assert missing.source == "no_evidence"
    assert closed.status == LotStatus.CLOSED


def test_historical_fallback_is_explicitly_non_validated():
    result = choose_fallback(
        status=None,
        issue_at=ISSUE,
        target_at=ISSUE + timedelta(hours=1),
        observed_at=None,
        fetched_at=None,
        is_stale=False,
        historical_status=LotStatus.LIMITED,
        historical_observed_at=ISSUE - timedelta(days=1),
    )
    assert result.source == "lot_history"
    assert result.research_only is True
