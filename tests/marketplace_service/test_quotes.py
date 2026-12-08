from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest

from services.shared.models import Listing, ListingState, PackageType
from tests.marketplace_service.conftest import at, book, iso, quote

JERUSALEM = ZoneInfo("Asia/Jerusalem")


async def test_create_quote_calculates_total(
    authed_client: httpx.AsyncClient, listing: Listing, frozen_clock: dict
) -> None:
    resp = await quote(authed_client, listing.id, at(10), at(12))
    assert resp.status_code == 201
    body = resp.json()
    assert body["total"] == "30.00"
    assert body["listing_id"] == str(listing.id)
    expected = frozen_clock["now"] + timedelta(minutes=15)
    assert body["expires_at"].replace("Z", "+00:00") == expected.isoformat()


@pytest.mark.parametrize(
    ("package", "price", "start", "end", "total"),
    [
        (PackageType.HOURLY, "15.00", (10, 0), (10, 1), "15.00"),  # 1 minute -> 1 started hour
        (PackageType.HOURLY, "15.00", (10, 0), (12, 1), "45.00"),  # 2h01 -> 3 hours
        (PackageType.DAILY, "100.00", (1, 0), (25, 0), "100.00"),  # exactly 24h
        (PackageType.DAILY, "100.00", (1, 0), (25, 1), "200.00"),  # 24h01 -> 2 days
        (PackageType.NIGHTLY, "40.00", (1, 0), (8, 0), "40.00"),  # flat
        (PackageType.HOURLY, "12.345", (10, 0), (11, 0), "12.35"),  # rounds half up
    ],
)
async def test_pricing_by_package(
    authed_client: httpx.AsyncClient,
    make_listing: Callable[..., Awaitable[Listing]],
    package: PackageType,
    price: str,
    start: tuple[int, int],
    end: tuple[int, int],
    total: str,
) -> None:
    window_end = at(0, day=3)
    lst = await make_listing(package=package, price=price, end_at=window_end)
    s = at(start[0]) + timedelta(minutes=start[1])
    e = at(end[0]) + timedelta(minutes=end[1])
    resp = await quote(authed_client, lst.id, s, e)
    assert resp.status_code == 201, resp.text
    assert resp.json()["total"] == total


async def test_monthly_quote_is_fixed_price_for_thirty_local_calendar_days(
    authed_client: httpx.AsyncClient,
    make_listing: Callable[..., Awaitable[Listing]],
) -> None:
    start = datetime(2030, 1, 1, 10, 0, tzinfo=JERUSALEM)
    end = datetime(2030, 1, 31, 10, 0, tzinfo=JERUSALEM)
    lst = await make_listing(
        package=PackageType.MONTHLY,
        price="1100.00",
        start_at=start,
        end_at=end,
    )

    resp = await quote(authed_client, lst.id, start, end)

    assert resp.status_code == 201, resp.text
    assert resp.json()["total"] == "1100.00"
    assert datetime.fromisoformat(resp.json()["end_at"].replace("Z", "+00:00")) == end.astimezone(
        UTC
    )


async def test_monthly_quote_rejects_shorter_than_thirty_calendar_days(
    authed_client: httpx.AsyncClient,
    make_listing: Callable[..., Awaitable[Listing]],
) -> None:
    start = datetime(2030, 1, 1, 10, 0, tzinfo=JERUSALEM)
    end = datetime(2030, 1, 30, 10, 0, tzinfo=JERUSALEM)
    lst = await make_listing(
        package=PackageType.MONTHLY,
        price="1100.00",
        start_at=start,
        end_at=datetime(2030, 1, 31, 10, 0, tzinfo=JERUSALEM),
    )

    resp = await quote(authed_client, lst.id, start, end)

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION"


def test_monthly_end_uses_jerusalem_calendar_days_across_daylight_saving() -> None:
    from services.marketplace_service.services.quotes import monthly_end

    start = datetime(2027, 3, 20, 10, 0, tzinfo=JERUSALEM)

    assert monthly_end(start) == datetime(2027, 4, 19, 10, 0, tzinfo=JERUSALEM).astimezone(UTC)


async def test_quote_outside_window_not_available(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    resp = await quote(authed_client, listing.id, at(23), at(25))
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "NOT_AVAILABLE"


async def test_quote_end_before_start_validation(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    resp = await quote(authed_client, listing.id, at(12), at(10))
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION"


async def test_quote_paused_listing_not_available(
    authed_client: httpx.AsyncClient, make_listing: Callable[..., Awaitable[Listing]]
) -> None:
    lst = await make_listing(state=ListingState.PAUSED)
    resp = await quote(authed_client, lst.id, at(10), at(12))
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "NOT_AVAILABLE"


async def test_quote_unknown_listing_404(authed_client: httpx.AsyncClient) -> None:
    resp = await quote(authed_client, "00000000-0000-0000-0000-000000000000", at(10), at(12))
    assert resp.status_code == 404


async def test_quote_conflicts_with_existing_booking(
    authed_client: httpx.AsyncClient, authed_client_b: httpx.AsyncClient, listing: Listing
) -> None:
    q = (await quote(authed_client_b, listing.id, at(10), at(12))).json()
    assert (await book(authed_client_b, q["id"], "k")).status_code == 201
    resp = await quote(authed_client, listing.id, at(11), at(13))
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


async def test_expired_quote_rejected(
    authed_client: httpx.AsyncClient, listing: Listing, frozen_clock: dict
) -> None:
    q = (await quote(authed_client, listing.id, at(10), at(12))).json()
    frozen_clock["now"] += timedelta(minutes=16)  # advance the clock past the 15 min TTL
    resp = await book(authed_client, q["id"], "k1")
    assert resp.status_code == 410
    assert resp.json()["error"]["code"] == "EXPIRED"


async def test_quote_valid_just_before_expiry(
    authed_client: httpx.AsyncClient, listing: Listing, frozen_clock: dict
) -> None:
    q = (await quote(authed_client, listing.id, at(10), at(12))).json()
    frozen_clock["now"] += timedelta(minutes=14, seconds=59)
    assert (await book(authed_client, q["id"], "k1")).status_code == 201


async def test_quote_requires_aware_datetimes(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    resp = await authed_client.post(
        "/v1/quotes",
        json={
            "listing_id": str(listing.id),
            "start_at": "2030-01-01T10:00:00",
            "end_at": iso(at(12)),
        },
    )
    assert resp.status_code == 422


async def test_get_quote_returns_own_quote(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    created = (await quote(authed_client, listing.id, at(10), at(12))).json()
    resp = await authed_client.get(f"/v1/quotes/{created['id']}")
    assert resp.status_code == 200
    assert resp.json() == created  # includes total and expires_at


async def test_get_quote_of_other_driver_forbidden(
    authed_client: httpx.AsyncClient, authed_client_b: httpx.AsyncClient, listing: Listing
) -> None:
    created = (await quote(authed_client, listing.id, at(10), at(12))).json()
    resp = await authed_client_b.get(f"/v1/quotes/{created['id']}")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


async def test_get_missing_quote_404(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.get("/v1/quotes/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


async def test_quote_datetimes_are_normalized_to_utc(
    authed_client: httpx.AsyncClient, listing: Listing
) -> None:
    tz = timezone(timedelta(hours=5))
    resp = await quote(authed_client, listing.id, at(10).astimezone(tz), at(12).astimezone(tz))
    assert resp.status_code == 201
    body = resp.json()
    for key, expected in (("start_at", at(10)), ("end_at", at(12))):
        assert body[key].endswith(("Z", "+00:00")), body[key]
        assert datetime.fromisoformat(body[key].replace("Z", "+00:00")) == expected
    fetched = (await authed_client.get(f"/v1/quotes/{body['id']}")).json()
    assert fetched["start_at"].endswith(("Z", "+00:00"))


async def test_quote_in_the_past_rejected(
    authed_client: httpx.AsyncClient, listing: Listing, frozen_clock: dict
) -> None:
    frozen_clock["now"] = at(10)
    resp = await quote(authed_client, listing.id, at(10) - timedelta(minutes=6), at(12))
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION"
    # within the 5 minute grace it is fine
    ok = await quote(authed_client, listing.id, at(10) - timedelta(minutes=4), at(12))
    assert ok.status_code == 201
