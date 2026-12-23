"""Which availability window prices a stay when several packages cover it."""

from datetime import datetime
from decimal import Decimal
from itertools import permutations
from zoneinfo import ZoneInfo

import pytest

from services.marketplace_service.services.quotes import covering_window, price_for
from services.shared.models import AvailabilityWindow, PackageType

JERUSALEM = ZoneInfo("Asia/Jerusalem")


def local(hour: int, day: int = 1) -> datetime:
    return datetime(2030, 1, day, hour, tzinfo=JERUSALEM)


def window(package: PackageType, price: str, start: datetime, end: datetime) -> AvailabilityWindow:
    return AvailabilityWindow(
        package_type=package, price=Decimal(price), start_at=start, end_at=end
    )


HOURLY = window(PackageType.HOURLY, "18", local(8), local(23))
DAILY = window(PackageType.DAILY, "110", local(7), local(19))
NIGHTLY = window(PackageType.NIGHTLY, "65", local(19), local(7, day=2))
MONTHLY = window(PackageType.MONTHLY, "1650", local(0), local(0, day=31))


@pytest.mark.parametrize(
    ("start", "end", "expected", "total"),
    [
        (local(9), local(11), HOURLY, "36.00"),  # daily starts earlier but costs 110
        (local(8), local(19), DAILY, "110.00"),  # 11 hours by the hour would cost 198
        (local(19), local(23), NIGHTLY, "65.00"),  # 4 hours by the hour would cost 72
        (local(0), local(0, day=31), MONTHLY, "1650.00"),  # exactly 30 calendar days
    ],
)
def test_cheapest_package_covers_the_stay_in_any_row_order(
    start: datetime, end: datetime, expected: AvailabilityWindow, total: str
) -> None:
    for windows in permutations([HOURLY, DAILY, NIGHTLY, MONTHLY]):
        chosen = covering_window(windows, start, end)
        assert chosen is expected
        assert price_for(chosen, start, end) == Decimal(total)


def test_equal_price_choice_does_not_depend_on_row_order() -> None:
    hourly = window(PackageType.HOURLY, "20", local(7), local(19))
    daily = window(PackageType.DAILY, "60", local(7), local(19))

    chosen = {
        covering_window(order, local(9), local(12)).package_type  # type: ignore[union-attr]
        for order in permutations([hourly, daily])
    }

    assert len(chosen) == 1
