import uuid
from collections.abc import Callable

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.models import Routine, User

PAYLOAD = {
    "destination_lat": 32.0853,
    "destination_lon": 34.7818,
    "day_of_week": 0,
    "departure_time": "08:30",
}


async def test_create_routine(authed_client: httpx.AsyncClient, user_a: User) -> None:
    resp = await authed_client.post("/v1/routines", json=PAYLOAD)
    assert resp.status_code == 201
    body = resp.json()
    assert body["day_of_week"] == 0
    assert body["user_id"] == str(user_a.id)
    assert body["destination_lat"] == 32.0853
    assert body["departure_time"] == "08:30"


async def test_list_returns_only_own_routines(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    routine_of_a: Routine,
) -> None:
    mine = await authed_client.get("/v1/routines")
    theirs = await authed_client_b.get("/v1/routines")
    assert [r["id"] for r in mine.json()] == [str(routine_of_a.id)]
    assert theirs.json() == []


async def test_update_routine(authed_client: httpx.AsyncClient, routine_of_a: Routine) -> None:
    resp = await authed_client.put(
        f"/v1/routines/{routine_of_a.id}",
        json={**PAYLOAD, "day_of_week": 3, "departure_time": "17:45"},
    )
    assert resp.status_code == 200
    assert resp.json()["day_of_week"] == 3
    assert resp.json()["departure_time"] == "17:45"


async def test_delete_routine(
    authed_client: httpx.AsyncClient, routine_of_a: Routine, db_session: AsyncSession
) -> None:
    resp = await authed_client.delete(f"/v1/routines/{routine_of_a.id}")
    assert resp.status_code == 204
    assert await db_session.get(Routine, routine_of_a.id) is None


async def test_delete_other_users_routine_forbidden(
    authed_client_b: httpx.AsyncClient, routine_of_a: Routine
) -> None:
    resp = await authed_client_b.delete(f"/v1/routines/{routine_of_a.id}")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


async def test_update_other_users_routine_forbidden(
    authed_client_b: httpx.AsyncClient, routine_of_a: Routine
) -> None:
    resp = await authed_client_b.put(f"/v1/routines/{routine_of_a.id}", json=PAYLOAD)
    assert resp.status_code == 403


async def test_missing_routine_is_404(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.delete(f"/v1/routines/{uuid.uuid4()}")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    "patch",
    [
        {"day_of_week": 7},
        {"day_of_week": -1},
        {"departure_time": "8:30"},
        {"departure_time": "24:00"},
        {"departure_time": "08:60"},
        {"departure_time": "nonsense"},
        {"destination_lat": 91},
        {"destination_lon": 181},
    ],
)
async def test_invalid_payload_is_422(
    authed_client: httpx.AsyncClient, patch: dict[str, object]
) -> None:
    resp = await authed_client.post("/v1/routines", json={**PAYLOAD, **patch})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION"


async def test_routines_require_auth(
    async_client: Callable[[object], httpx.AsyncClient],
) -> None:
    from services.user_service.main import app

    async with async_client(app) as client:
        resp = await client.get("/v1/routines")
    assert resp.status_code == 401


async def test_create_routine_v2_fields(authed_client: httpx.AsyncClient) -> None:
    payload = {
        **PAYLOAD,
        "enabled": False,
        "origin_lat": 32.0700,
        "origin_lon": 34.7700,
        "days_of_week": [0, 2, 4],
        "duration_minutes": 90,
        "max_budget_agorot": 5000,
        "radius_m": 600,
        "parking_kind": "public",
    }
    resp = await authed_client.post("/v1/routines", json=payload)
    assert resp.status_code == 201
    body = resp.json()
    assert body["enabled"] is False
    assert body["origin_lat"] == 32.0700
    assert body["days_of_week"] == [0, 2, 4]
    assert body["duration_minutes"] == 90
    assert body["parking_kind"] == "public"


async def test_enabled_defaults_to_true(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post("/v1/routines", json=PAYLOAD)
    assert resp.status_code == 201
    assert resp.json()["enabled"] is True


async def test_v2_optional_fields_default_to_none(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post("/v1/routines", json=PAYLOAD)
    assert resp.status_code == 201
    body = resp.json()
    assert body["origin_lat"] is None
    assert body["days_of_week"] is None
    assert body["duration_minutes"] is None


async def test_invalid_parking_kind_is_422(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post("/v1/routines", json={**PAYLOAD, "parking_kind": "unknown"})
    assert resp.status_code == 422


async def test_days_of_week_deduped_and_sorted(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post("/v1/routines", json={**PAYLOAD, "days_of_week": [3, 1, 3, 1]})
    assert resp.status_code == 201
    assert resp.json()["days_of_week"] == [1, 3]


async def test_update_routine_enables_disabled(
    authed_client: httpx.AsyncClient, routine_of_a: Routine
) -> None:
    # First disable it
    await authed_client.put(
        f"/v1/routines/{routine_of_a.id}",
        json={**PAYLOAD, "enabled": False},
    )
    # Then re-enable
    resp = await authed_client.put(
        f"/v1/routines/{routine_of_a.id}",
        json={**PAYLOAD, "enabled": True},
    )
    assert resp.status_code == 200
    assert resp.json()["enabled"] is True


async def _routine_with_origin(client: httpx.AsyncClient, **extra: object) -> dict:
    resp = await client.post(
        "/v1/routines", json={**PAYLOAD, "origin_lat": 32.07, "origin_lon": 34.77, **extra}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_legacy_update_preserves_routine_v2_fields(authed_client: httpx.AsyncClient) -> None:
    created = await _routine_with_origin(authed_client, max_budget_agorot=1050)
    resp = await authed_client.put(
        f"/v1/routines/{created['id']}", json={**PAYLOAD, "departure_time": "09:15"}
    )
    assert resp.status_code == 200
    assert (resp.json()["origin_lat"], resp.json()["max_budget_agorot"]) == (32.07, 1050)


@pytest.mark.parametrize(
    "origin", [{"origin_lat": 32.07}, {"origin_lon": 34.77}, {"origin_lat": None}]
)
async def test_unpaired_origin_is_rejected(
    authed_client: httpx.AsyncClient, origin: dict[str, float | None]
) -> None:
    created = await _routine_with_origin(authed_client)
    resp = await authed_client.put(f"/v1/routines/{created['id']}", json={**PAYLOAD, **origin})
    assert resp.status_code == 422, resp.text


async def test_origin_can_be_cleared_explicitly(authed_client: httpx.AsyncClient) -> None:
    created = await _routine_with_origin(authed_client)
    resp = await authed_client.put(
        f"/v1/routines/{created['id']}", json={**PAYLOAD, "origin_lat": None, "origin_lon": None}
    )
    assert (resp.json()["origin_lat"], resp.json()["origin_lon"]) == (None, None)


async def test_radius_matches_search_limit(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post("/v1/routines", json={**PAYLOAD, "radius_m": 5001})
    assert resp.status_code == 422


async def test_legacy_day_change_replaces_a_stale_multi_day_schedule(
    authed_client: httpx.AsyncClient,
) -> None:
    created = await _routine_with_origin(authed_client, day_of_week=1, days_of_week=[1, 3])

    kept = await authed_client.put(
        f"/v1/routines/{created['id']}", json={**PAYLOAD, "day_of_week": 1}
    )
    assert kept.json()["days_of_week"] == [1, 3]

    moved = await authed_client.put(
        f"/v1/routines/{created['id']}", json={**PAYLOAD, "day_of_week": 5}
    )
    assert (moved.json()["day_of_week"], moved.json()["days_of_week"]) == (5, None)
