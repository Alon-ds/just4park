"""Tests for route budget enforcement and concurrency control."""

import pytest

from services.public_lots_service.services.routes_client import (
    budget_remaining,
    release_budget,
    reserve_budget,
    reset_for_testing,
)
from services.shared.config import settings
from services.shared.errors import AppError


@pytest.fixture(autouse=True)
def _clean_budget():
    reset_for_testing()
    yield
    reset_for_testing()


def test_reserve_and_remaining() -> None:
    initial = budget_remaining()
    assert initial == settings.SEARCH_V2_ROUTE_CALLS_PER_DAY
    reserve_budget(3)
    assert budget_remaining() == initial - 3


def test_reserve_exceeding_budget_raises() -> None:
    reserve_budget(settings.SEARCH_V2_ROUTE_CALLS_PER_DAY)
    with pytest.raises(AppError) as exc:
        reserve_budget(1)
    assert exc.value.code == "ROUTES_BUDGET_EXHAUSTED"
    assert exc.value.status == 429


def test_zero_budget_rejects_immediately(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SEARCH_V2_ROUTE_CALLS_PER_DAY", 0)
    with pytest.raises(AppError) as exc:
        reserve_budget(1)
    assert exc.value.code == "ROUTES_BUDGET_EXHAUSTED"


def test_release_returns_budget() -> None:
    reserve_budget(5)
    remaining_after = budget_remaining()
    release_budget(2)
    assert budget_remaining() == remaining_after + 2


def test_release_does_not_exceed_total() -> None:
    reserve_budget(1)
    release_budget(100)
    assert budget_remaining() == settings.SEARCH_V2_ROUTE_CALLS_PER_DAY


def test_atomic_reservation_for_batch() -> None:
    reserve_budget(settings.SEARCH_V2_ROUTE_CALLS_PER_DAY - 2)
    with pytest.raises(AppError):
        reserve_budget(5)
    assert budget_remaining() == 2
