"""Seed the Host Sprint demo users and synthetic private listings.

Run with ``ENV=dev`` and a development DATABASE_URL. Re-running updates only the
seven named demo users and eight listings identified by ``demo_listing_id``.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.config import settings
from services.shared.database import SessionLocal
from services.shared.models import AvailabilityWindow, Listing, ListingState, PackageType, User

TZ = ZoneInfo("Asia/Jerusalem")
BASE = (32.0773, 34.7742)  # approximate center of Dizengoff Square, not an address
HOST_EMAILS = [f"host{i:02d}@just4park.test" for i in range(1, 5)]
DRIVER_EMAILS = [f"driver{i:02d}@just4park.test" for i in range(1, 4)]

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
    start = datetime.combine(day, time(hour % 24), tzinfo=TZ) + timedelta(days=hour // 24)
    end_hour = close if close > hour else close + 24
    end = datetime.combine(day, time(end_hour % 24), tzinfo=TZ) + timedelta(days=end_hour // 24)
    return start.astimezone(UTC), end.astimezone(UTC)


async def seed(session: AsyncSession) -> dict[str, int]:
    if settings.ENV != "dev":
        raise RuntimeError("Host demo seeding requires ENV=dev")
    users: dict[str, User] = {}
    for email in HOST_EMAILS + DRIVER_EMAILS:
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
    today = datetime.now(UTC).astimezone(TZ).date()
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
        for package, price in packages:
            if price is None:
                continue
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
                session.add(
                    AvailabilityWindow(
                        listing_id=listing.id,
                        start_at=start,
                        end_at=end,
                        package_type=package,
                        price=Decimal(price),
                    )
                )
        created += int(is_new)
    await session.commit()
    return {"users": len(users), "listings_created": created, "listings_total": len(SPECS)}


async def main() -> None:
    async with SessionLocal() as session:
        print(await seed(session))
    print("Demo account IDs:", *(HOST_EMAILS + DRIVER_EMAILS), sep="\n- ")
    print(
        "Demo logins use the local development quick-login form; no passwords are used or stored."
    )


if __name__ == "__main__":
    asyncio.run(main())
