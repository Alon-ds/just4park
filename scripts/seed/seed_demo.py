"""Seed demo users, listings, bookings, and routines.

Usage: ``python -m scripts.seed.seed_demo`` (uses DATABASE_URL). Idempotent: every row is looked up
by a natural key (user google_sub, listing host+location, booking idempotency key, ...) before
it is created, so re-running never duplicates anything. Public lots come from
``scripts.seed.seed_lots`` and are only seeded when the table is empty.

Dev-login compatible: demo users have ``google_sub = "dev:<email>"``.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from scripts.seed import seed_lots
from services.public_lots_service.services.demo_lot import DEMO_LOT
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
    PublicLot,
    Routine,
    User,
)

TZ = ZoneInfo("Asia/Jerusalem")
DRIVER, HOST, BOTH = "driver@demo.just4park", "host@demo.just4park", "both@demo.just4park"
USERS = {DRIVER: ["driver"], HOST: ["host"], BOTH: ["driver", "host"]}


@dataclass(frozen=True)
class ListingSpec:
    """The definition of one demo listing: the host, position, access type, package type, price and
    the hours of its daily window.
    """

    host: str
    lat: float
    lon: float
    access_type: str
    package: PackageType
    price: str
    open_hour: int  # local hour the daily window opens
    close_hour: int  # local hour it closes (may be < open_hour: closes next morning)


# Central Tel Aviv: Dizengoff, Rothschild, Ben Yehuda, Sheinkin, Allenby.
LISTINGS = [
    ListingSpec(HOST, 32.0786, 34.7740, "gate_code", PackageType.HOURLY, "14.00", 7, 23),
    ListingSpec(HOST, 32.0636, 34.7745, "remote_gate", PackageType.HOURLY, "18.00", 6, 22),
    ListingSpec(HOST, 32.0845, 34.7797, "attendant", PackageType.DAILY, "90.00", 6, 22),
    ListingSpec(BOTH, 32.0722, 34.7712, "key_box", PackageType.HOURLY, "12.00", 8, 20),
    ListingSpec(BOTH, 32.0690, 34.7710, "gate_code", PackageType.NIGHTLY, "35.00", 20, 8),
]


@dataclass(frozen=True)
class BookingSpec:
    """The definition of one demo booking: which listing, the driver, the day, the start hour, the
    number of hours and the status.
    """

    listing: int  # index into LISTINGS
    driver: str
    day_offset: int  # days from the first seed day
    start_hour: int  # local
    hours: int
    status: BookingStatus


# Demo reservations intentionally remain non-overlapping for both drivers and listings.
C, D, X, U = (
    BookingStatus.CONFIRMED,
    BookingStatus.COMPLETED,
    BookingStatus.CANCELLED,
    BookingStatus.IN_USE,
)
BOOKINGS = [
    BookingSpec(0, DRIVER, -3, 9, 3, D),
    BookingSpec(0, BOTH, -1, 10, 2, D),
    BookingSpec(1, DRIVER, -2, 8, 4, D),
    BookingSpec(0, DRIVER, 1, 9, 2, C),
    BookingSpec(1, BOTH, 1, 12, 3, C),
    BookingSpec(2, BOTH, 2, 9, 8, C),
    BookingSpec(3, BOTH, 3, 10, 2, C),
    BookingSpec(3, BOTH, 3, 14, 2, X),
    BookingSpec(1, DRIVER, 4, 9, 2, X),
    BookingSpec(2, BOTH, 0, 0, 0, U),  # in use right now (times computed from the clock)
]

ROUTINES = [
    ("\u05e2\u05d1\u05d5\u05d3\u05d4", 0, "08:30", 32.0853, 34.7818),  # Sunday, Azrieli area
    (
        "\u05d7\u05d3\u05e8 \u05db\u05d5\u05e9\u05e8",
        3,
        "18:00",
        32.0786,
        34.7740,
    ),  # Wednesday evening
]


async def _get_or_create_user(session: AsyncSession, email: str, roles: list[str]) -> User:
    """The demo user with this email, created if it does not exist; its roles are set to the given
    roles.
    """
    sub = f"dev:{email}"
    user = (
        await session.execute(select(User).where((User.google_sub == sub) | (User.email == email)))
    ).scalar_one_or_none()
    if user is None:
        user = User(email=email, google_sub=sub, roles=roles, routine_consent=email == DRIVER)
        session.add(user)
    else:
        user.roles = roles
    await session.flush()
    return user


def _local(day: date, hour: int) -> datetime:
    """The local-time datetime of a date and an hour (an hour of 24 or more moves to the next day)."""
    return datetime.combine(day, time(hour % 24), tzinfo=TZ) + timedelta(days=hour // 24)


async def _get_or_create_listing(
    session: AsyncSession, host: User, spec: ListingSpec, today: date
) -> tuple[Listing, bool]:
    """The demo listing of the host at that position, created with its availability window if it
    does not exist. Returns it and whether it is new.
    """
    listing = (
        await session.execute(
            select(Listing).where(
                Listing.host_id == host.id, Listing.lat == spec.lat, Listing.lon == spec.lon
            )
        )
    ).scalar_one_or_none()
    if listing is not None:
        return listing, False
    listing = Listing(
        host_id=host.id,
        lat=spec.lat,
        lon=spec.lon,
        access_type=spec.access_type,
        parking_right_type="owned",
        rental_eligibility="permitted",
        state=ListingState.ACTIVE,
    )
    session.add(listing)
    await session.flush()
    for offset in range(7):
        day = today + timedelta(days=offset)
        close = spec.close_hour if spec.close_hour > spec.open_hour else spec.close_hour + 24
        session.add(
            AvailabilityWindow(
                listing_id=listing.id,
                start_at=_local(day, spec.open_hour).astimezone(UTC),
                end_at=_local(day, close).astimezone(UTC),
                package_type=spec.package,
                price=Decimal(spec.price),
            )
        )
    return listing, True


def _booking_total(spec: ListingSpec, hours: int) -> Decimal:
    """The total of a demo booking: the hourly price times the hours, or the fixed price of other
    package types.
    """
    price = Decimal(spec.price)
    return price * hours if spec.package is PackageType.HOURLY else price


async def _seed_bookings(
    session: AsyncSession, users: dict[str, User], listings: list[Listing], now: datetime
) -> int:
    """Create the demo bookings that do not exist yet (each has a fixed key, so the seed can be
    repeated). Returns how many were created.
    """
    created = 0
    for n, b in enumerate(BOOKINGS):
        key = f"demo-booking-{n + 1}"
        if (
            await session.execute(select(Booking.id).where(Booking.idempotency_key == key))
        ).first():
            continue
        spec = LISTINGS[b.listing]
        if b.status is BookingStatus.IN_USE:
            start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
            end, hours = start + timedelta(hours=3), 3
        else:
            day = now.astimezone(TZ).date() + timedelta(days=b.day_offset)
            start = _local(day, b.start_hour).astimezone(UTC)
            end, hours = start + timedelta(hours=b.hours), b.hours
        booking = Booking(
            listing_id=listings[b.listing].id,
            driver_id=users[b.driver].id,
            start_at=start,
            end_at=end,
            status=b.status,
            idempotency_key=key,
        )
        session.add(booking)
        await session.flush()
        cancelled = b.status is BookingStatus.CANCELLED
        session.add(
            Payment(
                booking_id=booking.id,
                amount=_booking_total(spec, hours),
                status=PaymentStatus.REFUNDED if cancelled else PaymentStatus.PAID,
                provider="mock",
            )
        )
        created += 1
    return created


async def _seed_routines(session: AsyncSession, driver: User) -> int:
    """Create the demo routines of the driver that do not exist yet. Returns how many were created."""
    created = 0
    for label, day, hhmm, lat, lon in ROUTINES:
        exists = await session.scalar(
            select(func.count())
            .select_from(Routine)
            .where(Routine.user_id == driver.id, Routine.label == label)
        )
        if exists:
            continue
        session.add(
            Routine(
                user_id=driver.id,
                label=label,
                day_of_week=day,
                hour=int(hhmm[:2]),
                minute=int(hhmm[3:]),
                dest_lat=lat,
                dest_lon=lon,
            )
        )
        created += 1
    return created


async def seed(session: AsyncSession, now: datetime | None = None) -> dict[str, int]:
    """Seed everything; returns how many rows each step created on this run."""
    if settings.ENV != "dev":
        raise RuntimeError("Demo data seeding is allowed only in the development environment")
    now = now or datetime.now(UTC)
    summary: dict[str, int] = {}
    # public-lots-service may already have added its demo lot to an empty database.
    real_lots = select(func.count()).select_from(PublicLot).where(PublicLot.id != DEMO_LOT.id)
    if not await session.scalar(real_lots):
        await seed_lots.seed(session)
        summary["lots_seeded"] = 1
    users = {
        email: await _get_or_create_user(session, email, roles) for email, roles in USERS.items()
    }
    today = now.astimezone(TZ).date()
    listings: list[Listing] = []
    new_listings = 0
    for spec in LISTINGS:
        listing, is_new = await _get_or_create_listing(session, users[spec.host], spec, today)
        listings.append(listing)
        new_listings += is_new
    summary["listings"] = new_listings
    summary["bookings"] = await _seed_bookings(session, users, listings, now)
    summary["routines"] = await _seed_routines(session, users[DRIVER])
    await session.commit()
    return summary


async def main() -> None:
    """Run the seed and print what was created and the totals of users, listings, bookings and
    public lots.
    """
    async with SessionLocal() as session:
        created = await seed(session)
        counts = {
            "users": await session.scalar(select(func.count()).select_from(User)),
            "listings": await session.scalar(select(func.count()).select_from(Listing)),
            "bookings": await session.scalar(select(func.count()).select_from(Booking)),
            "public_lots": await session.scalar(select(func.count()).select_from(PublicLot)),
        }
    print("Created this run:", created)
    print("Totals:", counts)
    print("Dev-login emails:", ", ".join(USERS))


if __name__ == "__main__":
    asyncio.run(main())
