from collections.abc import Callable

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.models import LotStatus, PublicLot, SavedLot, User
from services.user_service.main import app
from services.user_service.services import saved_lots as svc


@pytest.fixture
async def lots(db_session: AsyncSession) -> list[PublicLot]:
    rows = [
        PublicLot(
            id=f"lot-{i}",
            source_id=f"lot-{i}",
            name=f"Lot {i}",
            lat=32.07 + i / 1000,
            lon=34.78,
            status=LotStatus.AVAILABLE,
            city="tel_aviv",
            address=f"Street {i}",
        )
        for i in range(3)
    ]
    db_session.add_all(rows)
    await db_session.commit()
    return rows


async def count(db_session: AsyncSession) -> int:
    return (await db_session.execute(select(func.count()).select_from(SavedLot))).scalar_one()


async def test_list_starts_empty(authed_client: httpx.AsyncClient, lots: list[PublicLot]) -> None:
    resp = await authed_client.get("/v1/saved-lots")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_save_returns_the_lot_details_and_lists_newest_first(
    authed_client: httpx.AsyncClient, lots: list[PublicLot]
) -> None:
    first = await authed_client.put("/v1/saved-lots/lot-0")
    assert first.status_code == 200
    body = first.json()
    assert body["lot_id"] == "lot-0"
    assert body["name"] == "Lot 0"
    assert body["address"] == "Street 0"
    assert body["city"] == "tel_aviv"
    assert body["saved_at"].endswith("Z") or "+00:00" in body["saved_at"]
    await authed_client.put("/v1/saved-lots/lot-2")
    listed = (await authed_client.get("/v1/saved-lots")).json()
    assert [row["lot_id"] for row in listed] == ["lot-2", "lot-0"]


async def test_saving_twice_keeps_one_row_and_the_first_save_time(
    authed_client: httpx.AsyncClient, lots: list[PublicLot], db_session: AsyncSession
) -> None:
    one = (await authed_client.put("/v1/saved-lots/lot-1")).json()
    two = await authed_client.put("/v1/saved-lots/lot-1")
    assert two.status_code == 200
    assert two.json()["saved_at"] == one["saved_at"]
    assert await count(db_session) == 1


async def test_saving_an_unknown_lot_is_not_found(
    authed_client: httpx.AsyncClient, lots: list[PublicLot], db_session: AsyncSession
) -> None:
    resp = await authed_client.put("/v1/saved-lots/nope")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"
    assert await count(db_session) == 0


async def test_remove_is_idempotent(
    authed_client: httpx.AsyncClient, lots: list[PublicLot], db_session: AsyncSession
) -> None:
    await authed_client.put("/v1/saved-lots/lot-0")
    assert (await authed_client.delete("/v1/saved-lots/lot-0")).status_code == 204
    assert (await authed_client.delete("/v1/saved-lots/lot-0")).status_code == 204
    assert (await authed_client.delete("/v1/saved-lots/never-saved")).status_code == 204
    assert await count(db_session) == 0


async def test_each_driver_has_their_own_list(
    authed_client: httpx.AsyncClient,
    authed_client_b: httpx.AsyncClient,
    lots: list[PublicLot],
) -> None:
    await authed_client.put("/v1/saved-lots/lot-0")
    assert (await authed_client_b.get("/v1/saved-lots")).json() == []
    await authed_client_b.put("/v1/saved-lots/lot-0")
    await authed_client_b.delete("/v1/saved-lots/lot-0")
    still_mine = (await authed_client.get("/v1/saved-lots")).json()
    assert [row["lot_id"] for row in still_mine] == ["lot-0"]


async def test_requires_authentication(
    async_client: Callable[[object], httpx.AsyncClient], lots: list[PublicLot]
) -> None:
    async with async_client(app) as client:
        for method, url in (
            ("get", "/v1/saved-lots"),
            ("put", "/v1/saved-lots/lot-0"),
            ("delete", "/v1/saved-lots/lot-0"),
        ):
            assert (await getattr(client, method)(url)).status_code == 401


async def test_cap_blocks_new_saves_but_not_repeats(
    authed_client: httpx.AsyncClient, lots: list[PublicLot], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(svc, "MAX_SAVED_LOTS", 2)
    await authed_client.put("/v1/saved-lots/lot-0")
    await authed_client.put("/v1/saved-lots/lot-1")
    blocked = await authed_client.put("/v1/saved-lots/lot-2")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "SAVED_LOT_LIMIT"
    assert (await authed_client.put("/v1/saved-lots/lot-1")).status_code == 200
    await authed_client.delete("/v1/saved-lots/lot-0")
    assert (await authed_client.put("/v1/saved-lots/lot-2")).status_code == 200


async def test_deleting_a_lot_removes_it_from_saved_lists(
    authed_client: httpx.AsyncClient, lots: list[PublicLot], db_session: AsyncSession
) -> None:
    await authed_client.put("/v1/saved-lots/lot-0")
    await authed_client.put("/v1/saved-lots/lot-1")
    await db_session.delete(await db_session.get(PublicLot, "lot-0"))
    await db_session.commit()
    listed = (await authed_client.get("/v1/saved-lots")).json()
    assert [row["lot_id"] for row in listed] == ["lot-1"]


async def test_rejects_an_oversized_lot_id(
    authed_client: httpx.AsyncClient, lots: list[PublicLot]
) -> None:
    assert (await authed_client.put(f"/v1/saved-lots/{'x' * 201}")).status_code == 422


async def test_deleting_a_user_removes_their_saved_lots(
    authed_client: httpx.AsyncClient,
    lots: list[PublicLot],
    db_session: AsyncSession,
    user_a: User,
) -> None:
    await authed_client.put("/v1/saved-lots/lot-0")
    await db_session.delete(await db_session.get(User, user_a.id))
    await db_session.commit()
    assert await count(db_session) == 0
