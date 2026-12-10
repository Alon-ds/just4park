import asyncio
import uuid
from collections.abc import Callable

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from services.shared.models import SavedLocation, User
from services.shared.schemas.user import SavedLocationCreate
from services.user_service.services import saved_locations as svc
from tests.conftest import TEST_DATABASE_URL, _test_database_connect_args

PAYLOAD = {
    "slot": "home",
    "name": "My Home",
    "address": "Dizengoff 1, Tel Aviv",
    "lat": 32.0853,
    "lon": 34.7818,
}

CUSTOM_PAYLOAD = {
    "slot": None,
    "name": "Coffee Shop",
    "address": "Rothschild 22, Tel Aviv",
    "lat": 32.0640,
    "lon": 34.7742,
}


async def test_create_saved_location(authed_client: httpx.AsyncClient, user_a: User) -> None:
    resp = await authed_client.post("/v1/saved-locations", json=PAYLOAD)
    assert resp.status_code == 201
    body = resp.json()
    assert body["slot"] == "home"
    assert body["name"] == "My Home"
    assert body["lat"] == 32.0853
    assert "id" in body


async def test_list_returns_own_locations(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    db_session: AsyncSession,
    user_a: User,
) -> None:
    await authed_client.post("/v1/saved-locations", json=PAYLOAD)
    mine = await authed_client.get("/v1/saved-locations")
    theirs = await authed_client_b.get("/v1/saved-locations")
    assert len(mine.json()) == 1
    assert theirs.json() == []


async def test_home_slot_is_unique_per_user(
    authed_client: httpx.AsyncClient,
) -> None:
    await authed_client.post("/v1/saved-locations", json=PAYLOAD)
    r2 = await authed_client.post(
        "/v1/saved-locations",
        json={**PAYLOAD, "address": "Allenby 10, Tel Aviv"},
    )
    assert r2.status_code == 201
    # Only one home should exist
    locations = (await authed_client.get("/v1/saved-locations")).json()
    homes = [loc for loc in locations if loc["slot"] == "home"]
    assert len(homes) == 1
    assert homes[0]["address"] == "Allenby 10, Tel Aviv"


async def test_custom_location_no_slot(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post("/v1/saved-locations", json=CUSTOM_PAYLOAD)
    assert resp.status_code == 201
    assert resp.json()["slot"] is None


async def test_multiple_custom_locations_allowed(authed_client: httpx.AsyncClient) -> None:
    await authed_client.post("/v1/saved-locations", json=CUSTOM_PAYLOAD)
    await authed_client.post(
        "/v1/saved-locations",
        json={**CUSTOM_PAYLOAD, "name": "Library", "lat": 32.0700, "lon": 34.7900},
    )
    locations = (await authed_client.get("/v1/saved-locations")).json()
    assert len(locations) == 2


async def test_update_saved_location(
    authed_client: httpx.AsyncClient,
    db_session: AsyncSession,
    user_a: User,
) -> None:
    created = (await authed_client.post("/v1/saved-locations", json=PAYLOAD)).json()
    loc_id = created["id"]
    resp = await authed_client.put(
        f"/v1/saved-locations/{loc_id}",
        json={**PAYLOAD, "name": "Updated Home"},
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "Updated Home"


async def test_delete_saved_location(
    authed_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    created = (await authed_client.post("/v1/saved-locations", json=PAYLOAD)).json()
    loc_id = created["id"]
    resp = await authed_client.delete(f"/v1/saved-locations/{loc_id}")
    assert resp.status_code == 204
    loc = await db_session.get(SavedLocation, uuid.UUID(loc_id))
    assert loc is None


async def test_other_user_cannot_update(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
) -> None:
    created = (await authed_client.post("/v1/saved-locations", json=PAYLOAD)).json()
    loc_id = created["id"]
    resp = await authed_client_b.put(
        f"/v1/saved-locations/{loc_id}",
        json={**PAYLOAD, "name": "Stolen"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


async def test_other_user_cannot_delete(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
) -> None:
    created = (await authed_client.post("/v1/saved-locations", json=PAYLOAD)).json()
    loc_id = created["id"]
    resp = await authed_client_b.delete(f"/v1/saved-locations/{loc_id}")
    assert resp.status_code == 403


async def test_invalid_slot_is_422(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post(
        "/v1/saved-locations",
        json={**PAYLOAD, "slot": "garage"},
    )
    assert resp.status_code == 422


async def test_invalid_lat_is_422(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post(
        "/v1/saved-locations",
        json={**PAYLOAD, "lat": 95.0},
    )
    assert resp.status_code == 422


async def test_missing_location_is_404(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.delete(f"/v1/saved-locations/{uuid.uuid4()}")
    assert resp.status_code == 404


async def test_saved_locations_require_auth(
    async_client: Callable[[object], httpx.AsyncClient],
) -> None:
    from services.user_service.main import app

    async with async_client(app) as client:
        resp = await client.get("/v1/saved-locations")
    assert resp.status_code == 401


async def _independent_sessions() -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(TEST_DATABASE_URL, connect_args=_test_database_connect_args())
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def test_losing_a_concurrent_slot_insert_updates_the_winning_row(
    db_session: AsyncSession, user_a: User
) -> None:
    """Another session inserts the slot after our lookup and before our insert commits."""
    engine, factory = await _independent_sessions()
    try:
        async with factory() as winner, factory() as loser:
            winning = SavedLocation(user_id=user_a.id, slot="home", name="First", lat=32, lon=34)
            winner.add(winning)
            await winner.flush()  # holds the unique index entry, still invisible to others

            # The request-scoped session loads the user, exactly as get_current_user does.
            loser_user = await loser.get(User, user_a.id)
            assert loser_user is not None
            pending = asyncio.create_task(
                svc.upsert_saved_location(loser, loser_user, SavedLocationCreate(**PAYLOAD))
            )
            await asyncio.sleep(0.5)
            assert not pending.done(), "expected the second insert to wait on the first"
            await winner.commit()
            result = await pending

            assert result.id == winning.id
            assert result.address == PAYLOAD["address"]
        rows = (await db_session.execute(select(SavedLocation))).scalars().all()
        assert len(rows) == 1
    finally:
        await engine.dispose()


async def test_concurrent_slot_writes_from_two_accounts_stay_isolated(
    db_session: AsyncSession, user_a: User, user_b: User
) -> None:
    engine, factory = await _independent_sessions()

    async def write(user_id: uuid.UUID, address: str) -> uuid.UUID:
        async with factory() as session:
            user = await session.get(User, user_id)
            assert user is not None
            data = SavedLocationCreate(**{**PAYLOAD, "address": address})
            return (await svc.upsert_saved_location(session, user, data)).id

    try:
        ids = await asyncio.gather(write(user_a.id, "A street"), write(user_b.id, "B street"))
        assert ids[0] != ids[1]
        rows = (await db_session.execute(select(SavedLocation))).scalars().all()
        assert {(r.user_id, r.address) for r in rows} == {
            (user_a.id, "A street"),
            (user_b.id, "B street"),
        }
    finally:
        await engine.dispose()


async def test_saved_location_text_is_trimmed(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post(
        "/v1/saved-locations", json={**PAYLOAD, "name": " Home ", "address": " Dizengoff 1 "}
    )
    assert resp.status_code == 201
    assert (resp.json()["name"], resp.json()["address"]) == ("Home", "Dizengoff 1")


async def test_blank_name_is_rejected(authed_client: httpx.AsyncClient) -> None:
    resp = await authed_client.post("/v1/saved-locations", json={**PAYLOAD, "name": "   "})
    assert resp.status_code == 422
