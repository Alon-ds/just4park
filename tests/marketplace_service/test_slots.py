from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from services.marketplace_service.services.quotes import JERUSALEM
from services.marketplace_service.services.slots import Slot, range_total, slot_bounds, slot_dates


def test_day_slot_bounds_local() -> None:
    s, e = slot_bounds(date(2027, 1, 10), Slot.DAY)
    assert s.astimezone(JERUSALEM).hour == 7 and e.astimezone(JERUSALEM).hour == 19
    assert e - s == timedelta(hours=12)


def test_night_slot_crosses_midnight() -> None:
    s, e = slot_bounds(date(2027, 1, 10), Slot.NIGHT)
    assert s.astimezone(JERUSALEM) == datetime(2027, 1, 10, 19, tzinfo=JERUSALEM)
    assert e.astimezone(JERUSALEM) == datetime(2027, 1, 11, 7, tzinfo=JERUSALEM)


def test_night_slot_on_dst_start_is_11_hours() -> None:
    s, e = slot_bounds(date(2027, 3, 25), Slot.NIGHT)
    assert e - s == timedelta(hours=11)


def test_slot_dates_inclusive_and_limits() -> None:
    assert len(slot_dates(date(2027, 1, 1), date(2027, 1, 7))) == 7
    with pytest.raises(ValueError):
        slot_dates(date(2027, 1, 2), date(2027, 1, 1))
    with pytest.raises(ValueError):
        slot_dates(date(2027, 1, 1), date(2028, 1, 1))


def test_range_total_uses_monthly_when_cheaper() -> None:
    assert range_total([Decimal("40")] * 7, Decimal("900")) == Decimal("280.00")
    assert range_total([Decimal("40")] * 31, Decimal("900")) == Decimal("940.00")
    assert range_total([Decimal("40")] * 31, None) == Decimal("1240.00")
