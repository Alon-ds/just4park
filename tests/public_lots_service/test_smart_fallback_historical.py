from datetime import UTC, datetime, timedelta

from services.public_lots_service.services.smart_fallback import choose_fallback
from services.shared.models import LotStatus


def test_historical_probability_becomes_categorical_heuristic_without_probability_output():
    issue = datetime(2026, 12, 12, 10, tzinfo=UTC)
    result = choose_fallback(
        status=None,
        issue_at=issue,
        target_at=issue + timedelta(hours=1),
        observed_at=None,
        fetched_at=None,
        is_stale=False,
        historical_probability=0.72,
        historical_observed_at=issue - timedelta(days=1),
    )
    assert result.status == LotStatus.AVAILABLE
    assert result.source == "lot_history"
    assert result.research_only is True


def test_historical_status_given_as_a_plain_string_yields_a_lot_status():
    """The route passes HistoricalEvidence.status, a str from JSON; callers use .status.value."""
    from datetime import UTC, datetime

    from services.public_lots_service.services.smart_fallback import choose_fallback
    from services.shared.models import LotStatus

    now = datetime(2026, 12, 28, 8, tzinfo=UTC)
    result = choose_fallback(
        status=LotStatus.UNKNOWN,
        issue_at=now,
        target_at=now,
        observed_at=None,
        fetched_at=None,
        is_stale=False,
        historical_status="AVAILABLE",
        historical_observed_at=now,
    )
    assert isinstance(result.status, LotStatus)
    assert result.status.value == "AVAILABLE" and result.source == "lot_history"
