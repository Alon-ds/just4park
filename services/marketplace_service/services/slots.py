"""Day/night booking slots for the driver calendar (Asia/Jerusalem local time).

A day slot is 07:00-19:00 local; a night slot runs 19:00 local to 07:00 local the next
morning. A slot is identified by the local date it starts on.
"""

import enum
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from services.marketplace_service.services.quotes import CENT, JERUSALEM

MAX_RANGE_DAYS = 365
MONTH_DAYS = 30
DAY_START = time(7)
NIGHT_START = time(19)


class Slot(enum.StrEnum):
    """A part of the day that can be booked: the day slot or the night slot."""

    DAY = "day"
    NIGHT = "night"


def slot_bounds(day: date, slot: Slot) -> tuple[datetime, datetime]:
    """Return the start and end (in UTC) of a day slot or night slot that starts on a local Jerusalem
    date.

    The day slot is 07:00-19:00. The night slot is 19:00 until 07:00 the next morning.
    """
    if slot is Slot.DAY:
        start = datetime.combine(day, DAY_START, tzinfo=JERUSALEM)
        end = datetime.combine(day, NIGHT_START, tzinfo=JERUSALEM)
    else:
        start = datetime.combine(day, NIGHT_START, tzinfo=JERUSALEM)
        end = datetime.combine(day + timedelta(days=1), DAY_START, tzinfo=JERUSALEM)
    return start.astimezone(UTC), end.astimezone(UTC)


def slot_dates(start: date, end: date) -> list[date]:
    """List all dates from `start` to `end`, including both. Raises ValueError if the end is before the
    start or if there are more than 365 dates.
    """
    if end < start:
        raise ValueError("end date must not be before start date")
    count = (end - start).days + 1
    if count > MAX_RANGE_DAYS:
        raise ValueError(f"range may cover at most {MAX_RANGE_DAYS} days")
    return [start + timedelta(days=i) for i in range(count)]


def range_total(slot_prices: list[Decimal], monthly_price: Decimal | None) -> Decimal:
    """Add up the prices of all the slots in a range.

    If there is a monthly price, every full block of 30 slots may be charged at the monthly price
    instead, when that is cheaper. The rest is charged slot by slot.
    """
    total = sum(slot_prices, Decimal(0))
    if monthly_price is not None:
        full = len(slot_prices) // MONTH_DAYS
        if full:
            rest = sum(slot_prices[full * MONTH_DAYS :], Decimal(0))
            total = min(total, full * monthly_price + rest)
    return Decimal(total).quantize(CENT)
