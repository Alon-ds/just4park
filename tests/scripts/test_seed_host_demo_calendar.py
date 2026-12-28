from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from scripts.seed.seed_host_demo import closed_week, demo_booking_runs

TODAY = date(2026, 12, 15)


def test_closed_week_is_seven_days_in_next_month() -> None:
    week = closed_week("DEMO-001", TODAY)
    assert len(week) == 7
    assert all(d.year == 2027 and d.month == 1 for d in week)
    assert all(b - a == timedelta(days=1) for a, b in zip(week, week[1:], strict=False))


def test_booking_runs_are_deterministic() -> None:
    assert demo_booking_runs("DEMO-001", TODAY) == demo_booking_runs("DEMO-001", TODAY)
    assert demo_booking_runs("DEMO-001", TODAY) != demo_booking_runs("DEMO-002", TODAY)


def test_booking_runs_density_and_bounds() -> None:
    for n in range(1, 9):
        demo_id = f"DEMO-{n:03d}"
        runs = demo_booking_runs(demo_id, TODAY)
        closed = set(closed_week(demo_id, TODAY))
        booked = 0
        for _slot, start, end in runs:
            length = (end - start).days + 1
            assert 1 <= length <= 7
            for i in range(length):
                d = start + timedelta(days=i)
                assert TODAY + timedelta(days=1) <= d <= TODAY + timedelta(days=90)
                assert d not in closed
            booked += length
        assert 0.25 <= booked / (2 * 90) <= 0.35, (demo_id, booked)


async def test_seed_twice_is_stable(db_session: AsyncSession) -> None:
    from sqlalchemy import func, select

    from scripts.seed.seed_host_demo import SEED_KEY_PREFIX, seed
    from services.shared.models import Booking

    first = await seed(db_session)
    second = await seed(db_session)
    assert first["demo_bookings"] > 100
    assert second["demo_bookings"] == first["demo_bookings"]
    count = await db_session.scalar(
        select(func.count())
        .select_from(Booking)
        .where(Booking.idempotency_key.startswith(SEED_KEY_PREFIX))
    )
    assert count == second["demo_bookings"]
