import uuid
from collections.abc import Awaitable, Callable
from datetime import timedelta
from io import BytesIO
from typing import Any

import httpx
import pytest
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from services.marketplace_service.services import listings as listing_svc
from services.shared.auth import create_jwt
from services.shared.config import settings
from services.shared.errors import AppError
from services.shared.models import Booking, BookingStatus, Listing, ListingState, PackageType, User
from services.shared.schemas.listing import ListingCreate
from tests.marketplace_service.conftest import CENTER, at, iso


def payload(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "lat": CENTER[0],
        "lon": CENTER[1],
        "city": "tel_aviv",
        "access_type": "gate_code",
        "parking_right_type": "owned",
        "rental_eligibility": "permitted",
        "listing_metadata": {"demo": True, "title": "Synthetic space"},
        "availability_windows": [
            {
                "start_at": iso(at(8)),
                "end_at": iso(at(20)),
                "package_type": "hourly",
                "price": 15.0,
            }
        ],
    }
    body.update(overrides)
    return body


def valid_png() -> bytes:
    output = BytesIO()
    Image.new("RGB", (2, 2), (30, 120, 90)).save(output, format="PNG")
    return output.getvalue()


async def test_health(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.get("/health")
    body = resp.json()
    assert body["status"] in ("ok", "degraded")
    assert body["service"] == "marketplace-service"
    assert "db" in body


async def test_create_listing_as_host(authed_host_client: httpx.AsyncClient, host_a: Any) -> None:
    resp = await authed_host_client.post("/v1/listings", json=payload())
    assert resp.status_code == 201
    body = resp.json()
    assert body["host_id"] == str(host_a.id)
    assert body["state"] == "active"
    assert body["city"] == "tel_aviv"
    assert body["availability_windows"][0]["price"] == "15.00"
    assert body["listing_metadata"]["title"] == "Synthetic space"
    got = await authed_host_client.get(f"/v1/listings/{body['id']}")
    assert got.status_code == 200
    assert got.json()["id"] == body["id"]


async def test_create_listing_requires_host_role(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post("/v1/listings", json=payload())
    assert resp.status_code == 403
    draft_resp = await authed_client.post("/v1/listings/drafts", json=payload())
    assert draft_resp.status_code == 403


async def test_draft_is_private_and_cannot_be_published_by_host(
    authed_host_client: httpx.AsyncClient,
    authed_client: httpx.AsyncClient,
    host_a: Any,
) -> None:
    created = await authed_host_client.post("/v1/listings/drafts", json=payload())
    assert created.status_code == 201
    listing_id = created.json()["id"]
    assert created.json()["state"] == "draft"
    assert created.json()["host_id"] == str(host_a.id)
    assert (await authed_host_client.get(f"/v1/listings/{listing_id}")).status_code == 200
    assert (await authed_client.get(f"/v1/listings/{listing_id}")).status_code == 404
    edited = await authed_host_client.put(
        f"/v1/listings/{listing_id}", json={"access_type": "open"}
    )
    assert edited.status_code == 200
    assert edited.json()["state"] == "draft"
    assert (
        await authed_host_client.put(f"/v1/listings/{listing_id}", json={"state": "active"})
    ).status_code == 403
    assert (
        await authed_host_client.put(f"/v1/listings/{listing_id}", json={"state": "paused"})
    ).status_code == 403
    params: dict[str, str | float] = {
        "lat": CENTER[0],
        "lon": CENTER[1],
        "start_at": iso(at(10)),
        "end_at": iso(at(12)),
    }
    assert (await authed_client.get("/v1/listings/search", params=params)).json() == []
    assert (
        await authed_client.post(
            "/v1/quotes",
            json={"listing_id": listing_id, "start_at": iso(at(10)), "end_at": iso(at(12))},
        )
    ).status_code == 422


async def test_legacy_active_creation_is_development_only(
    authed_host_client: httpx.AsyncClient, host_a: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "JWT_SECRET", "a-long-nondefault-test-secret-padding!")
    authed_host_client.headers["Authorization"] = f"Bearer {create_jwt(host_a.id, ['host'])}"
    resp = await authed_host_client.post("/v1/listings", json=payload())
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PUBLICATION_REVIEW_REQUIRED"


async def test_service_cannot_create_active_listing_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    async with AsyncSession() as session:
        with pytest.raises(AppError) as error:
            await listing_svc.create_listing(
                session, uuid.uuid4(), ListingCreate.model_validate(payload()), draft=False
            )
    assert error.value.status == 403


async def test_listings_require_auth(
    async_client: Callable[..., httpx.AsyncClient],
) -> None:
    from services.marketplace_service.main import app

    async with async_client(app) as client:
        assert (await client.post("/v1/listings", json=payload())).status_code == 401
        assert (await client.get("/v1/listings/mine")).status_code == 401


async def test_development_demo_inventory_returns_database_rows(
    authed_client: httpx.AsyncClient, make_listing: Callable[..., Awaitable[Listing]]
) -> None:
    await make_listing(listing_metadata={"demo": True, "demo_listing_id": "DEMO-001"})
    await make_listing(listing_metadata={"demo": False})
    response = await authed_client.get("/v1/listings/demo-inventory")
    assert response.status_code == 200
    assert [row["listing_metadata"]["demo_listing_id"] for row in response.json()] == ["DEMO-001"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"parking_right_type": "shared"},
        {"parking_right_type": "restricted"},
        {"rental_eligibility": "unknown"},
        {"rental_eligibility": "prohibited"},
    ],
)
async def test_ineligible_listing_blocked(
    authed_host_client: httpx.AsyncClient, overrides: dict[str, str]
) -> None:
    resp = await authed_host_client.post("/v1/listings", json=payload(**overrides))
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "LISTING_NOT_ELIGIBLE"


async def test_window_end_must_follow_start(authed_host_client: httpx.AsyncClient) -> None:
    bad = [{"start_at": iso(at(9)), "end_at": iso(at(9)), "package_type": "hourly", "price": 1}]
    resp = await authed_host_client.post("/v1/listings", json=payload(availability_windows=bad))
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION"


async def test_edit_listing_by_owner(
    authed_host_client: httpx.AsyncClient, listing: Listing
) -> None:
    resp = await authed_host_client.put(
        f"/v1/listings/{listing.id}",
        json={
            "access_type": "open",
            "state": "paused",
            "vehicle_limits": {"max_height_m": 2.0},
            "availability_windows": [
                {
                    "start_at": iso(at(1)),
                    "end_at": iso(at(5)),
                    "package_type": "nightly",
                    "price": "40",
                }
            ],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["access_type"] == "open"
    assert body["state"] == "paused"
    assert body["vehicle_limits"] == {"max_height_m": 2.0}
    assert [w["package_type"] for w in body["availability_windows"]] == ["nightly"]
    assert body["availability_windows"][0]["price"] == "40.00"


async def test_partial_update_keeps_other_fields(
    authed_host_client: httpx.AsyncClient, listing: Listing
) -> None:
    resp = await authed_host_client.put(f"/v1/listings/{listing.id}", json={"state": "paused"})
    body = resp.json()
    assert body["access_type"] == "gate_code"
    assert len(body["availability_windows"]) == 1


async def test_availability_update_cannot_remove_confirmed_booking_coverage(
    authed_host_client: httpx.AsyncClient,
    authed_client: httpx.AsyncClient,
    listing: Listing,
) -> None:
    start = at(10)
    end = at(12)
    quote = await authed_client.post(
        "/v1/quotes",
        json={"listing_id": str(listing.id), "start_at": iso(start), "end_at": iso(end)},
    )
    assert quote.status_code == 201, quote.text
    booking = await authed_client.post(
        "/v1/bookings",
        json={"quote_id": quote.json()["id"], "idempotency_key": "reserve-before-edit"},
    )
    assert booking.status_code == 201, booking.text

    changed_window = {
        "start_at": iso(start + timedelta(hours=3)),
        "end_at": iso(end + timedelta(hours=3)),
        "package_type": "hourly",
        "price": 15.0,
    }
    update = await authed_host_client.put(
        f"/v1/listings/{listing.id}", json={"availability_windows": [changed_window]}
    )

    assert update.status_code == 409
    assert update.json()["error"]["code"] == "AVAILABILITY_CONFLICT"


async def test_existing_active_listing_cannot_be_reclassified_as_draft(
    authed_host_client: httpx.AsyncClient, listing: Listing
) -> None:
    resp = await authed_host_client.put(f"/v1/listings/{listing.id}", json={"state": "draft"})
    assert resp.status_code == 403


async def test_edit_listing_by_other_host_forbidden(
    authed_host_b_client: httpx.AsyncClient, listing: Listing
) -> None:
    resp = await authed_host_b_client.put(
        f"/v1/listings/{listing.id}", json={"access_type": "open"}
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


async def test_listing_image_upload_gallery_and_draft_ownership(
    authed_host_client: httpx.AsyncClient,
    authed_host_b_client: httpx.AsyncClient,
    authed_client: httpx.AsyncClient,
    async_client: Callable[[Any], httpx.AsyncClient],
    listing: Listing,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from services.marketplace_service.main import app
    from services.marketplace_service.services import media_storage

    monkeypatch.setattr(media_storage, "MEDIA_ROOT", tmp_path)
    png = valid_png()
    uploaded = await authed_host_client.post(
        f"/v1/listings/{listing.id}/images",
        files={"file": ("cover.png", png, "image/png")},
    )
    assert uploaded.status_code == 201, uploaded.text
    image = uploaded.json()
    assert image["is_cover"] is True
    assert image["position"] == 0

    gallery = await authed_client.get(f"/v1/listings/{listing.id}/images")
    assert gallery.status_code == 200
    assert [item["id"] for item in gallery.json()] == [image["id"]]
    assert (await authed_client.get(image["url"])).content == png
    anonymous_client = async_client(app)
    try:
        public_content = await anonymous_client.get(image["url"])
        assert public_content.status_code == 200
        assert public_content.content == png
    finally:
        await anonymous_client.aclose()

    draft = await authed_host_client.post("/v1/listings/drafts", json=payload())
    assert draft.status_code == 201, draft.text
    draft_image = await authed_host_client.post(
        f"/v1/listings/{draft.json()['id']}/images",
        files={"file": ("private.png", png, "image/png")},
    )
    assert draft_image.status_code == 201, draft_image.text
    denied = await authed_client.get(draft_image.json()["url"])
    assert denied.status_code == 404
    anonymous_client = async_client(app)
    try:
        assert (await anonymous_client.get(draft_image.json()["url"])).status_code == 404
    finally:
        await anonymous_client.aclose()
    wrong_owner = await authed_host_b_client.get(f"/v1/listings/{draft.json()['id']}/images")
    assert wrong_owner.status_code == 404


async def test_listing_image_upload_rejects_mime_spoofing(
    authed_host_client: httpx.AsyncClient,
    listing: Listing,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from services.marketplace_service.services import media_storage

    monkeypatch.setattr(media_storage, "MEDIA_ROOT", tmp_path)
    response = await authed_host_client.post(
        f"/v1/listings/{listing.id}/images",
        files={"file": ("payload.png", b"not an image", "image/png")},
    )
    assert response.status_code == 415


async def test_listing_image_upload_rejects_truncated_image_bytes(
    authed_host_client: httpx.AsyncClient, listing: Listing
) -> None:
    response = await authed_host_client.post(
        f"/v1/listings/{listing.id}/images",
        files={"file": ("broken.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")},
    )
    assert response.status_code == 415


async def test_listing_image_upload_rejects_oversized_payload(
    authed_host_client: httpx.AsyncClient, listing: Listing
) -> None:
    response = await authed_host_client.post(
        f"/v1/listings/{listing.id}/images",
        files={
            "file": ("large.png", b"\x89PNG\r\n\x1a\n" + b"0" * (10 * 1024 * 1024 + 1), "image/png")
        },
    )
    assert response.status_code == 413


async def test_listing_gallery_cover_order_and_delete(
    authed_host_client: httpx.AsyncClient,
    listing: Listing,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from services.marketplace_service.services import media_storage

    monkeypatch.setattr(media_storage, "MEDIA_ROOT", tmp_path)
    png = valid_png()
    images = []
    for name in ("first.png", "second.png"):
        response = await authed_host_client.post(
            f"/v1/listings/{listing.id}/images",
            files={"file": (name, png, "image/png")},
        )
        assert response.status_code == 201, response.text
        images.append(response.json())

    cover = await authed_host_client.put(
        f"/v1/listings/{listing.id}/images/{images[1]['id']}/cover"
    )
    assert cover.status_code == 200 and cover.json()["is_cover"]
    ordered = await authed_host_client.put(
        f"/v1/listings/{listing.id}/images/order",
        json={"image_ids": [images[1]["id"], images[0]["id"]]},
    )
    assert [image["position"] for image in ordered.json()] == [0, 1]

    removed = await authed_host_client.delete(f"/v1/listings/{listing.id}/images/{images[1]['id']}")
    assert removed.status_code == 204
    remaining = await authed_host_client.get(f"/v1/listings/{listing.id}/images")
    assert len(remaining.json()) == 1
    assert remaining.json()[0]["is_cover"] is True


async def test_edit_missing_listing_404(authed_host_client: httpx.AsyncClient) -> None:
    resp = await authed_host_client.put(
        "/v1/listings/00000000-0000-0000-0000-000000000000", json={"access_type": "open"}
    )
    assert resp.status_code == 404


async def test_get_missing_listing_404(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.get("/v1/listings/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


async def test_mine_returns_only_own_listings(
    authed_host_client: httpx.AsyncClient,
    make_listing: Callable[..., Awaitable[Listing]],
    host_b: Any,
    listing: Listing,
) -> None:
    await make_listing(host=host_b)
    resp = await authed_host_client.get("/v1/listings/mine")
    assert resp.status_code == 200
    assert [item["id"] for item in resp.json()] == [str(listing.id)]


async def test_search_filters_and_sorts(
    authed_client: httpx.AsyncClient, make_listing: Callable[..., Awaitable[Listing]]
) -> None:
    near = await make_listing(lat=CENTER[0] + 0.001)  # ~111 m
    far = await make_listing(lat=CENTER[0] + 0.004)  # ~445 m
    await make_listing(lat=CENTER[0] + 0.05)  # out of radius
    await make_listing(lat=CENTER[0] + 0.002, state=ListingState.PAUSED)
    shared = await make_listing(lat=CENTER[0] + 0.002)
    shared.parking_right_type = "shared"
    unknown = await make_listing(lat=CENTER[0] + 0.002)
    unknown.rental_eligibility = "unknown"
    await make_listing(lat=CENTER[0] + 0.002, price="99.00")  # over max_price
    await make_listing(lat=CENTER[0] + 0.002, start_at=at(12))  # window starts too late
    resp = await authed_client.get(
        "/v1/listings/search",
        params={
            "lat": CENTER[0],
            "lon": CENTER[1],
            "radius_m": 1000,
            "start_at": iso(at(10)),
            "end_at": iso(at(12)),
            "max_price": "40",
        },
    )
    assert resp.status_code == 200
    items = resp.json()
    assert [i["id"] for i in items] == [str(near.id), str(far.id)]
    assert items[0]["distance_m"] < items[1]["distance_m"]
    assert items[0]["total"] == "30.00"


async def test_search_excludes_booked_slot(
    authed_client: httpx.AsyncClient, authed_client_b: httpx.AsyncClient, listing: Listing
) -> None:
    from tests.marketplace_service.conftest import book, quote

    q = (await quote(authed_client_b, listing.id, at(10), at(12))).json()
    assert (await book(authed_client_b, q["id"], "k")).status_code == 201
    params: dict[str, str | float] = {
        "lat": CENTER[0],
        "lon": CENTER[1],
        "start_at": iso(at(11)),
        "end_at": iso(at(13)),
    }
    assert (await authed_client.get("/v1/listings/search", params=params)).json() == []
    params = {"lat": CENTER[0], "lon": CENTER[1], "start_at": iso(at(12)), "end_at": iso(at(13))}
    assert len((await authed_client.get("/v1/listings/search", params=params)).json()) == 1


async def test_search_radius_validated(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.get(
        "/v1/listings/search",
        params={
            "lat": 32,
            "lon": 34,
            "radius_m": 5001,
            "start_at": iso(at(10)),
            "end_at": iso(at(12)),
        },
    )
    assert resp.status_code == 422


async def test_package_type_enum_exposed() -> None:
    assert {p.value for p in PackageType} == {"hourly", "daily", "nightly", "monthly"}


async def test_listing_metadata_location_and_vehicle_edits_persist(
    authed_host_client: httpx.AsyncClient,
    authed_host_b_client: httpx.AsyncClient,
    authed_client: httpx.AsyncClient,
    listing: Listing,
) -> None:
    response = await authed_host_client.put(
        f"/v1/listings/{listing.id}",
        json={
            "lat": 32.08,
            "lon": 34.77,
            "city": "tel_aviv",
            "parking_right_type": "owned",
            "rental_eligibility": "permitted",
            "listing_metadata": {
                "title": "Dizengoff covered parking",
                "description": "Low ceiling",
            },
            "access_instructions": "Use host-only access code 4129",
            "vehicle_limits": {"max_length_m": 4.5},
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["lat"] == 32.08
    assert response.json()["listing_metadata"]["title"] == "Dizengoff covered parking"
    assert response.json()["vehicle_limits"] == {"max_length_m": 4.5}
    assert "access_instructions" not in response.json()
    private = await authed_host_client.get(f"/v1/listings/{listing.id}/host-details")
    assert private.status_code == 200
    assert private.json()["access_instructions"] == "Use host-only access code 4129"
    wrong_host = await authed_host_b_client.get(f"/v1/listings/{listing.id}/host-details")
    assert wrong_host.status_code == 403
    driver_view = await authed_client.get(f"/v1/listings/{listing.id}")
    assert driver_view.status_code == 200
    assert "access_instructions" not in driver_view.json()


async def test_availability_update_preserves_held_booking(
    authed_host_client: httpx.AsyncClient,
    listing: Listing,
    driver_a: User,
    db_session: AsyncSession,
) -> None:
    db_session.add(
        Booking(
            listing_id=listing.id,
            driver_id=driver_a.id,
            start_at=at(2),
            end_at=at(3),
            status=BookingStatus.HELD,
            idempotency_key="held-before-calendar-edit",
        )
    )
    await db_session.commit()
    response = await authed_host_client.put(
        f"/v1/listings/{listing.id}",
        json={
            "availability_windows": [
                {
                    "start_at": iso(at(4)),
                    "end_at": iso(at(6)),
                    "package_type": "hourly",
                    "price": 20,
                }
            ]
        },
    )
    assert response.status_code == 409


async def test_private_search_returns_uploaded_gallery(
    authed_host_client: httpx.AsyncClient,
    authed_client: httpx.AsyncClient,
    listing: Listing,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from services.marketplace_service.services import media_storage

    monkeypatch.setattr(media_storage, "MEDIA_ROOT", tmp_path)
    png = valid_png()
    uploaded = await authed_host_client.post(
        f"/v1/listings/{listing.id}/images", files={"file": ("cover.png", png, "image/png")}
    )
    assert uploaded.status_code == 201
    search = await authed_client.get(
        "/v1/listings/search",
        params={"lat": CENTER[0], "lon": CENTER[1], "start_at": iso(at(1)), "end_at": iso(at(2))},
    )
    assert search.status_code == 200
    assert search.json()[0]["images"][0]["id"] == uploaded.json()["id"]


async def test_listing_rejects_overlapping_windows_for_same_package(
    authed_host_client: httpx.AsyncClient, listing: Listing
) -> None:
    response = await authed_host_client.put(
        f"/v1/listings/{listing.id}",
        json={
            "availability_windows": [
                {
                    "start_at": iso(at(1)),
                    "end_at": iso(at(5)),
                    "package_type": "hourly",
                    "price": 10,
                },
                {
                    "start_at": iso(at(4)),
                    "end_at": iso(at(6)),
                    "package_type": "hourly",
                    "price": 12,
                },
            ]
        },
    )
    assert response.status_code == 422


async def test_host_booking_inbox_returns_activity_timestamp_and_newest_first(
    authed_host_client: httpx.AsyncClient,
    authed_client: httpx.AsyncClient,
    listing: Listing,
    db_session: AsyncSession,
) -> None:
    from datetime import UTC, datetime

    from sqlalchemy import update

    from services.shared.models import Booking
    from tests.marketplace_service.conftest import quote

    first_quote = await quote(authed_client, listing.id, at(1), at(2))
    second_quote = await quote(authed_client, listing.id, at(3), at(4))
    first = await authed_client.post(
        "/v1/bookings/requests",
        json={"quote_id": first_quote.json()["id"], "idempotency_key": "oldest-inbox-request"},
    )
    second = await authed_client.post(
        "/v1/bookings/requests",
        json={"quote_id": second_quote.json()["id"], "idempotency_key": "newest-inbox-request"},
    )
    assert first.status_code == second.status_code == 201
    now = datetime(2030, 1, 1, tzinfo=UTC)
    await db_session.execute(
        update(Booking).where(Booking.id == first.json()["id"]).values(created_at=now)
    )
    await db_session.execute(
        update(Booking)
        .where(Booking.id == second.json()["id"])
        .values(created_at=now.replace(minute=1))
    )
    await db_session.commit()
    inbox = await authed_host_client.get(
        f"/v1/listings/{listing.id}/bookings", params={"status": "pending"}
    )
    assert inbox.status_code == 200
    assert inbox.json()[0]["id"] == second.json()["id"]
    assert inbox.json()[0]["created_at"] > inbox.json()[1]["created_at"]
