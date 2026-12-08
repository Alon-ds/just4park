"""Regression tests for quotes.covering_window selection logic.

These lock the behavior that the type-only fix at quotes.py:102 must preserve:
an empty/non-covering set yields None, a monthly window is preferred when the
requested interval is a valid 30-day interval, otherwise the earliest-starting
covering window wins. Exercised through AvailabilityWindowCreate so the schema
overload path (the one that produced the mypy union-attr error) is covered.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from services.marketplace_service.services.quotes import covering_window, monthly_end
from services.shared.models import PackageType
from services.shared.schemas.listing import AvailabilityWindowCreate

JERUSALEM = ZoneInfo("Asia/Jerusalem")


def _win(
    start: datetime,
    end: datetime,
    package: PackageType = PackageType.HOURLY,
    price: str = "10.00",
) -> AvailabilityWindowCreate:
    return AvailabilityWindowCreate(
        start_at=start, end_at=end, package_type=package, price=Decimal(price)
    )


def test_empty_windows_returns_none() -> None:
    s = datetime(2030, 1, 1, 10, tzinfo=UTC)
    assert covering_window([], s, s + timedelta(hours=2)) is None


def test_no_covering_window_returns_none() -> None:
    s = datetime(2030, 1, 1, 10, tzinfo=UTC)
    # Window ends before the requested interval ends -> does not cover.
    window = _win(s, s + timedelta(hours=1))
    assert covering_window([window], s, s + timedelta(hours=2)) is None


def test_single_covering_window_is_returned() -> None:
    s = datetime(2030, 1, 1, 10, tzinfo=UTC)
    window = _win(s - timedelta(hours=1), s + timedelta(hours=3))
    result = covering_window([window], s, s + timedelta(hours=2))
    assert result is window


def test_earliest_starting_window_wins_tie() -> None:
    s = datetime(2030, 1, 1, 10, tzinfo=UTC)
    early = _win(s - timedelta(hours=2), s + timedelta(hours=5))
    late = _win(s - timedelta(hours=1), s + timedelta(hours=5))
    result = covering_window([late, early], s, s + timedelta(hours=2))
    assert result is early


def test_valid_monthly_preferred_over_non_monthly() -> None:
    start = datetime(2030, 1, 1, 10, tzinfo=JERUSALEM).astimezone(UTC)
    end = monthly_end(start)
    monthly = _win(start, end, package=PackageType.MONTHLY, price="500.00")
    hourly = _win(start, end, package=PackageType.HOURLY, price="10.00")
    result = covering_window([hourly, monthly], start, end)
    assert result is monthly


def test_non_monthly_when_interval_not_a_valid_month() -> None:
    s = datetime(2030, 1, 1, 10, tzinfo=UTC)
    # Requested interval is 2 hours, so a MONTHLY window is not "valid_monthly".
    monthly = _win(s - timedelta(hours=1), s + timedelta(days=40), package=PackageType.MONTHLY)
    hourly = _win(s - timedelta(hours=1), s + timedelta(days=40), package=PackageType.HOURLY)
    result = covering_window([monthly, hourly], s, s + timedelta(hours=2))
    assert result is hourly
