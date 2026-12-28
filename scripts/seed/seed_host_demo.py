"""Seed the Host Sprint demo users and synthetic private listings.

Run with ``ENV=dev`` and a development DATABASE_URL. Re-running updates only the
seven named demo users and eight listings identified by ``demo_listing_id``.
"""

from __future__ import annotations

import asyncio
import calendar
import random
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services.slots import Slot, slot_bounds
from services.shared.config import settings
from services.shared.database import SessionLocal
from services.shared.models import (
    AvailabilityWindow,
    Booking,
    BookingStatus,
    Listing,
    ListingState,
    PackageType,
    Payment,
    PaymentStatus,
    User,
)

TZ = ZoneInfo("Asia/Jerusalem")
BASE = (32.0773, 34.7742)  # approximate center of Dizengoff Square, not an address
HOST_EMAILS = [f"host{i:02d}@just4park.test" for i in range(1, 5)]
DRIVER_EMAILS = [f"driver{i:02d}@just4park.test" for i in range(1, 4)]
# Seed-only drivers who own the random demo bookings, so the three login drivers stay free
# to book and the per-driver no-overlap constraint is never hit across demo listings.
GUEST_EMAILS = [f"guest{i:02d}@just4park.test" for i in range(1, 13)]
SEED_KEY_PREFIX = "demo-seed:"
CALENDAR_DAYS = 365
BOOKED_DAYS = 90

# Area, offset lat/lon, hourly, daily, nightly, monthly, access, dimensions, description, schedule
SPECS = [
    (
        "Dizengoff Square",
        0.0000,
        0.0000,
        12,
        75,
        40,
        1200,
        "gate_code",
        "2.5 × 5.2 מ׳",
        "חניה מקורה עם שער חשמלי",
        (6, 23),
    ),
    (
        "Frishman",
        0.0012,
        0.0021,
        9,
        55,
        30,
        900,
        "remote_gate",
        "2.4 × 5.0 מ׳",
        "חניה מוצלת עם כניסה בשלט",
        (7, 21),
    ),
    (
        "Reines",
        -0.0017,
        0.0013,
        18,
        110,
        65,
        1650,
        "attendant",
        "2.8 × 5.6 מ׳",
        "מקום רחב לרכב משפחתי",
        (8, 23),
    ),
    (
        "Pinsker",
        0.0022,
        -0.0011,
        None,
        None,
        None,
        1100,
        "key_box",
        "2.5 × 5.1 מ׳",
        "השכרה חודשית בלבד, גישה עצמאית",
        (0, 24),
    ),
    (
        "Bar Kochva",
        -0.0010,
        -0.0022,
        10,
        60,
        35,
        1000,
        "gate_code",
        "2.3 × 4.9 מ׳",
        "חניה קומפקטית לרכב קטן",
        (9, 22),
    ),
    (
        "Bograshov",
        0.0028,
        0.0017,
        15,
        90,
        50,
        1400,
        "remote_gate",
        "2.6 × 5.4 מ׳",
        "חניה מקורה עם גישה נוחה",
        (6, 22),
    ),
    (
        "Ben Ami",
        -0.0027,
        -0.0015,
        None,
        None,
        45,
        None,
        "attendant",
        "2.5 × 5.2 מ׳",
        "תעריף לילי בלבד",
        (20, 8),
    ),
    (
        "King George",
        0.0008,
        -0.0031,
        None,
        None,
        None,
        950,
        "gate_code",
        "2.4 × 5.0 מ׳",
        "השכרה חודשית במתחם סגור",
        (0, 24),
    ),
]


def window_for(day: date, hour: int, close: int) -> tuple[datetime, datetime]:
    """The start and end (in UTC) of a daily availability window from a local date, an opening hour
    and a closing hour; a closing hour that is not later than the opening hour means the next
    morning.
    """
    start = datetime.combine(day, time(hour % 24), tzinfo=TZ) + timedelta(days=hour // 24)
    end_hour = close if close > hour else close + 24
    end = datetime.combine(day, time(end_hour % 24), tzinfo=TZ) + timedelta(days=end_hour // 24)
    return start.astimezone(UTC), end.astimezone(UTC)


def closed_week(demo_id: str, today: date) -> list[date]:
    """Seven consecutive dates inside next calendar month, fixed per listing and month."""
    first = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    days_in_month = calendar.monthrange(first.year, first.month)[1]
    rng = random.Random(f"{demo_id}:closed:{first.isoformat()}")
    start = first + timedelta(days=rng.randint(0, days_in_month - 7))
    return [start + timedelta(days=i) for i in range(7)]


def demo_booking_runs(demo_id: str, today: date) -> list[tuple[Slot, date, date]]:
    """Random booked runs of 1-7 dates per slot over the next 90 days, about 30% of slots."""
    closed = set(closed_week(demo_id, today))
    horizon = [today + timedelta(days=i) for i in range(1, BOOKED_DAYS + 1)]
    runs: list[tuple[Slot, date, date]] = []
    for slot in Slot:
        rng = random.Random(f"{demo_id}:{slot.value}:{today.isoformat()}")
        target = round(rng.uniform(0.27, 0.33) * BOOKED_DAYS)
        booked: set[date] = set()
        while len(booked) < target:
            start = rng.choice(horizon)
            if start in booked or start in closed:
                continue
            length = rng.randint(1, 7)
            end = start
            while (
                (end - start).days + 1 < length
                and len(booked) + (end - start).days + 1 < target
                and (nxt := end + timedelta(days=1)) <= horizon[-1]
                and nxt not in booked
                and nxt not in closed
            ):
                end = nxt
            booked.update(start + timedelta(days=i) for i in range((end - start).days + 1))
            runs.append((slot, start, end))
    return sorted(runs, key=lambda run: (run[0].value, run[1]))


def slot_prices(daily: int | None, nightly: int | None, monthly: int | None) -> dict[Slot, int]:
    """Day/night prices; monthly-only listings get prices derived from the monthly rate."""
    day = daily if daily is not None else (round(monthly / 30) if monthly else None)
    night = (
        nightly if nightly is not None else (round(day * 0.6) if day and daily is None else None)
    )
    return {slot: price for slot, price in ((Slot.DAY, day), (Slot.NIGHT, night)) if price}


async def seed_calendar(
    session: AsyncSession,
    listing: Listing,
    demo_id: str,
    prices: dict[Slot, int],
    guests: list[User],
    guest_busy: dict[object, list[tuple[datetime, datetime]]],
    today: date,
) -> int:
    """Day/night windows for a year, minus a closed week, plus random grouped demo bookings."""
    closed = set(closed_week(demo_id, today))
    for offset in range(CALENDAR_DAYS):
        day = today + timedelta(days=offset)
        if day in closed:
            continue
        for slot, price in prices.items():
            start, end = slot_bounds(day, slot)
            package = PackageType.DAILY if slot is Slot.DAY else PackageType.NIGHTLY
            session.add(
                AvailabilityWindow(
                    listing_id=listing.id,
                    start_at=start,
                    end_at=end,
                    package_type=package,
                    price=Decimal(price),
                )
            )
    seeded = select(Booking.id).where(
        Booking.listing_id == listing.id, Booking.idempotency_key.startswith(SEED_KEY_PREFIX)
    )
    await session.execute(delete(Payment).where(Payment.booking_id.in_(seeded)))
    await session.execute(
        delete(Booking).where(
            Booking.listing_id == listing.id, Booking.idempotency_key.startswith(SEED_KEY_PREFIX)
        )
    )
    real = (await session.scalars(select(Booking).where(Booking.listing_id == listing.id))).all()
    created = 0
    for slot, first, last in demo_booking_runs(demo_id, today):
        if slot not in prices:
            continue
        span = (slot_bounds(first, slot)[0], slot_bounds(last, slot)[1])
        if any(b.start_at < span[1] and b.end_at > span[0] for b in real):
            continue  # never displace a real booking
        guest = next(
            (
                g
                for g in guests
                if not any(s < span[1] and e > span[0] for s, e in guest_busy[g.id])
            ),
            None,
        )
        if guest is None:
            continue
        guest_busy[guest.id].append(span)
        group_id = uuid.uuid4()
        for i in range((last - first).days + 1):
            day = first + timedelta(days=i)
            start, end = slot_bounds(day, slot)
            booking = Booking(
                listing_id=listing.id,
                driver_id=guest.id,
                start_at=start,
                end_at=end,
                status=BookingStatus.CONFIRMED,
                idempotency_key=f"{SEED_KEY_PREFIX}{demo_id}:{slot.value}:{day.isoformat()}",
                booking_group_id=group_id,
            )
            session.add(booking)
            await session.flush()
            session.add(
                Payment(
                    booking_id=booking.id,
                    amount=Decimal(prices[slot]),
                    status=PaymentStatus.PAID,
                    provider="mock",
                )
            )
            created += 1
    return created


async def seed(session: AsyncSession) -> dict[str, int]:
    """Create or update the host-sprint demo users and their synthetic private listings
    (development environment only). Running it again updates only the demo rows.
    """
    if settings.ENV != "dev":
        raise RuntimeError("Host demo seeding requires ENV=dev")
    users: dict[str, User] = {}
    for email in HOST_EMAILS + DRIVER_EMAILS + GUEST_EMAILS:
        roles = ["host"] if email in HOST_EMAILS else ["driver"]
        user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, google_sub=f"dev:{email}", roles=roles)
            session.add(user)
        else:
            user.google_sub = f"dev:{email}"
            user.roles = roles
        users[email] = user
    await session.flush()

    created = 0
    demo_bookings = 0
    today = datetime.now(UTC).astimezone(TZ).date()
    guests = [users[email] for email in GUEST_EMAILS]
    # Drop every earlier demo booking first: guests hold bookings across listings, so a
    # per-listing cleanup would let a stale booking collide with a fresh one.
    stale = select(Booking.id).where(Booking.idempotency_key.startswith(SEED_KEY_PREFIX))
    await session.execute(delete(Payment).where(Payment.booking_id.in_(stale)))
    await session.execute(
        delete(Booking).where(Booking.idempotency_key.startswith(SEED_KEY_PREFIX))
    )
    guest_busy: dict[object, list[tuple[datetime, datetime]]] = {}
    for guest in guests:
        guest_busy[guest.id] = [
            (b.start_at, b.end_at)
            for b in (
                await session.scalars(
                    select(Booking).where(
                        Booking.driver_id == guest.id,
                        ~Booking.idempotency_key.startswith(SEED_KEY_PREFIX),
                    )
                )
            ).all()
        ]
    for index, spec in enumerate(SPECS, 1):
        (
            area,
            dlat,
            dlon,
            hourly,
            daily,
            nightly,
            monthly,
            access,
            dimensions,
            description,
            hours,
        ) = spec
        demo_id = f"DEMO-{index:03d}"
        host = users[HOST_EMAILS[(index - 1) // 2]]
        metadata = {
            "demo": True,
            "demo_label": "חניה סינתטית להדגמה",
            "demo_listing_id": demo_id,
            "title": f"חניה באזור {area}",
            "area": area,
            "description": description,
            "dimensions": dimensions,
            "image_url": f"/demo-parking/demo-{index:03d}.svg",
            "gallery_image_urls": [
                f"/demo-parking/demo-{index:03d}-{view}.svg" for view in range(1, 6)
            ],
            "price_ils": {
                k: v
                for k, v in {
                    "hourly": hourly,
                    "daily": daily,
                    "nightly": nightly,
                    "monthly": monthly,
                }.items()
                if v is not None
            },
            "coordinates_approximate": True,
            "navigation_enabled": False,
        }
        listing = await session.scalar(
            select(Listing).where(
                Listing.listing_metadata["demo_listing_id"].as_string() == demo_id
            )
        )
        is_new = listing is None
        if listing is None:
            listing = Listing(
                host_id=host.id,
                lat=BASE[0] + dlat,
                lon=BASE[1] + dlon,
                access_type=access,
                parking_right_type="owned",
                rental_eligibility="permitted",
                state=ListingState.ACTIVE,
            )
            session.add(listing)
            await session.flush()
        listing.host_id = host.id
        listing.lat, listing.lon = BASE[0] + dlat, BASE[1] + dlon
        listing.city = "tel_aviv"
        listing.access_type = access
        listing.parking_right_type = "owned"
        listing.rental_eligibility = "permitted"
        listing.vehicle_limits = {
            "max_length_m": 5.2,
            "max_width_m": 2.0,
            "covered": index in {1, 3, 6},
        }
        listing.listing_metadata = metadata
        listing.state = ListingState.ACTIVE
        old = (
            await session.scalars(
                select(AvailabilityWindow).where(AvailabilityWindow.listing_id == listing.id)
            )
        ).all()
        for window in old:
            await session.delete(window)
        packages = [
            (PackageType.HOURLY, hourly),
            (PackageType.DAILY, daily),
            (PackageType.NIGHTLY, nightly),
            (PackageType.MONTHLY, monthly),
        ]
        prices = slot_prices(daily, nightly, monthly)
        closed = set(closed_week(demo_id, today))
        for package, price in packages:
            if price is None or package in {PackageType.DAILY, PackageType.NIGHTLY}:
                continue  # day/night slot windows come from seed_calendar
            offsets = (0, 30, 60) if package is PackageType.MONTHLY else range(60)
            for offset in offsets:
                day = today + timedelta(days=offset)
                start_hour, end_hour = hours
                start, end = window_for(day, start_hour, end_hour)
                if package is PackageType.MONTHLY:
                    end = start + timedelta(days=30)
                if (
                    package is not PackageType.MONTHLY
                    and offset in {4, 10, 18, 26, 34, 42, 50, 58}
                    and index in {2, 5}
                ):
                    continue  # visible unavailable dates for the demo inventory
                if package is not PackageType.MONTHLY and day in closed:
                    continue  # the demo listing's closed week
                session.add(
                    AvailabilityWindow(
                        listing_id=listing.id,
                        start_at=start,
                        end_at=end,
                        package_type=package,
                        price=Decimal(price),
                    )
                )
        await session.flush()
        demo_bookings += await seed_calendar(
            session, listing, demo_id, prices, guests, guest_busy, today
        )
        created += int(is_new)
    await session.commit()
    return {
        "users": len(users),
        "listings_created": created,
        "listings_total": len(SPECS),
        "demo_bookings": demo_bookings,
    }


async def main() -> None:
    """Run the seed and print the demo account ids. The demo logins use the dev quick-login; no
    passwords exist.
    """
    async with SessionLocal() as session:
        print(await seed(session))
    print("Demo account IDs:", *(HOST_EMAILS + DRIVER_EMAILS), sep="\n- ")
    print(
        "Demo logins use the local development quick-login form; no passwords are used or stored."
    )


if __name__ == "__main__":
    asyncio.run(main())
