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
