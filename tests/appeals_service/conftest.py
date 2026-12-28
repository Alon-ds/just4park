import json
import os
import subprocess
from collections.abc import AsyncGenerator, Awaitable, Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from scripts.db.database_target_guard import expected_source_revision
from services.appeals_service.main import app
from services.appeals_service.services import clock, extraction
from services.shared.database import Base
from services.shared.models import User

NOW = datetime(2026, 11, 29, 10, 0, tzinfo=UTC)

# Small, fully decodable PNG fixture used by preprocessing and fake extraction tests.
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDAT\x08\xd7c\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82"
)
PDF = b"%PDF-1.4\n" + b"ticket-pdf-bytes"

GOOD_RAW: dict[str, Any] = {
    "ticket_number": {"value": "12345678", "confidence": 0.97},
    "authority": {
        "value": "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1-\u05d9\u05e4\u05d5",
        "confidence": 0.95,
    },
    "violation_date": {"value": "2026-11-20", "confidence": 0.9},
    "violation_time": {"value": "17:28", "confidence": 0.93},
    "violation_reason": {
        "value": "\u05d7\u05e0\u05d9\u05d4 \u05d1\u05d0\u05d6\u05d5\u05e8 \u05d0\u05d3\u05d5\u05dd \u05dc\u05d1\u05df",
        "confidence": 0.85,
    },
    "violation_code": {"value": "\u05e1\u05e2\u05d9\u05e3 122 \u05d0. (\u05d1)", "confidence": 0.8},
    "vehicle_plate": {"value": "12-345-67", "confidence": 0.6},
    "location": {
        "value": "\u05e8\u05d7\u05d5\u05d1 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3 100",
        "confidence": 0.9,
    },
    "amount": {"value": "250 ₪", "confidence": 0.9},
    "inspector_note": {
        "value": "\u05d4\u05e2\u05e8\u05ea \u05e4\u05e7\u05d7 \u05dc\u05d3\u05d5\u05d2\u05de\u05d4",
        "confidence": 0.7,
    },
    "payment_deadline": {"value": "2027-01-31", "confidence": 0.9},
}


class FakeExtractor:
    def __init__(self, raw: dict[str, Any] | None = None, fail: bool = False) -> None:
        self.raw = GOOD_RAW if raw is None else raw
        self.fail = fail
        self.calls: list[tuple[str, bytes]] = []

    async def extract(self, content_type: str, data: bytes) -> dict[str, Any]:
        self.calls.append((content_type, data))
        if self.fail:
            raise RuntimeError("model unavailable")
        return self.raw


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> dict[str, datetime]:
    state = {"now": NOW}
    monkeypatch.setattr(clock, "utcnow", lambda: state["now"])
    return state


@pytest.fixture
def fake_extractor() -> Iterator[FakeExtractor]:
    fake = FakeExtractor()
    extraction.set_extractor(fake)
    yield fake
    extraction.set_extractor(None)


@pytest.fixture
async def driver(make_user: Callable[..., Awaitable[User]]) -> User:
    return await make_user(email="appeal-driver@example.com")


@pytest.fixture
async def other_driver(make_user: Callable[..., Awaitable[User]]) -> User:
    return await make_user(email="appeal-other@example.com")


@pytest.fixture
async def client(
    authed_client_factory: Callable[..., httpx.AsyncClient], driver: User
) -> AsyncGenerator[httpx.AsyncClient]:
    async with authed_client_factory(app, driver) as c:
        yield c


_APPEALS_TEST_PROFILES = (
    (
        "APPEALS_SPRINT02_SOURCE_REVISION",
        "appeals-sprint02-test-postgres-1",
        "appeals-sprint02-test",
        "appeals_sprint02_test",
        "appeals_sprint02_runner",
        55463,
    ),
    (
        "APPEALS_SPRINT03_SOURCE_REVISION",
        "appeals-sprint03-verify-v2-postgres-1",
        "appeals-sprint03-verify-v2",
        "appeals_sprint03_service_test",
        "appeals_sprint03_service_test_runner",
        55466,
    ),
    (
        "APPEALS_SPRINT04_FINAL_RECHECK_SOURCE_REVISION",
        "appeals-sprint04-final-recheck-postgres-1",
        "appeals-sprint04-final-recheck",
        "appeals_sprint04_final_recheck_test",
        "appeals_sprint04_final_recheck_runner",
        55474,
    ),
    (
        "APPEALS_SPRINT05B_SOURCE_REVISION",
        "appeals-sprint05b-test-postgres-1",
        "appeals-sprint05b-test",
        "appeals_sprint05b_api",
        "appeals_sprint05b_api_runner",
        55476,
    ),
)


def _verify_isolated_appeals_target(database_url: str) -> tuple[str, str, str, int]:
    url = make_url(database_url)
    root = Path(__file__).resolve().parents[2]
    profile = next(
        (
            value
            for value in _APPEALS_TEST_PROFILES
            if url.port == value[5] and url.database == value[3] and url.username == value[4]
        ),
        None,
    )
    if profile is None or url.host != "127.0.0.1":
        raise RuntimeError("Appeals tests require an approved isolated database and role")
    revision_env, container_name, project, database_name, role_name, port = profile
    revision = os.environ.get(revision_env, "")
    if revision != expected_source_revision(root):
        raise RuntimeError("Appeals test database source revision does not match this checkout")
    try:
        raw = subprocess.run(
            ["docker", "inspect", container_name],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        container = json.loads(raw)[0]
    except (OSError, subprocess.CalledProcessError, IndexError, json.JSONDecodeError) as exc:
        raise RuntimeError("Cannot verify disposable Appeals Compose database identity") from exc
    labels = container.get("Config", {}).get("Labels") or {}
    published = container.get("NetworkSettings", {}).get("Ports", {}).get("5432/tcp") or []
    if (
        labels.get("com.docker.compose.project") != project
        or Path(labels.get("com.docker.compose.project.working_dir", "/invalid")).resolve() != root
        or labels.get("com.docker.compose.service") != "postgres"
        or labels.get("org.opencontainers.image.revision") != revision
        or not any(
            item.get("HostIp") == "127.0.0.1" and item.get("HostPort") == str(port)
            for item in published
        )
        or "/var/lib/postgresql/data" not in container.get("HostConfig", {}).get("Tmpfs", {})
    ):
        raise RuntimeError("Appeals test Compose labels, source, port, or tmpfs do not match")
    return database_name, role_name, container_name, port


async def _verify_appeals_test_identity(connection, database_url: str) -> None:
    url = make_url(database_url)
    profile = next(
        value
        for value in _APPEALS_TEST_PROFILES
        if url.port == value[5] and url.database == value[3] and url.username == value[4]
    )
    database_name, role_name = profile[3], profile[4]
    row = (
        await connection.execute(
            text(
                """SELECT current_database(), current_user, role.rolsuper,
                          pg_get_userbyid(database.datdba), inet_server_addr()::text,
                          inet_server_port()
                   FROM pg_database AS database
                   JOIN pg_roles AS role ON role.rolname = current_user
                   WHERE database.datname = current_database()"""
            )
        )
    ).one()
    database, user, is_superuser, owner, address, port = row
    if (
        database != url.database
        or user != url.username
        or database != database_name
        or user != role_name
        or is_superuser
        or owner != role_name
        or not address
        or port != 5432
    ):
        raise RuntimeError("Appeals test connection identity does not match disposable target")


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession]:
    """Override the shared fixture with a fresh test-only tmpfs database, never the dev DB."""
    if os.environ.get("CI", "").lower() == "true" and not os.environ.get(
        "APPEALS_ISOLATED_TEST_DATABASE_URL"
    ):
        # GitHub CI has no owner Docker profile: use the CI disposable database under the
        # same identity and approval guards as the shared test fixture.
        from tests.conftest import (
            TEST_DATABASE_URL,
            _test_database_connect_args,
            _validate_test_url_configuration,
            assert_disposable_test_database,
        )

        _validate_test_url_configuration()
        ci_engine = create_async_engine(
            TEST_DATABASE_URL, connect_args=_test_database_connect_args()
        )
        try:
            async with ci_engine.begin() as connection:
                await assert_disposable_test_database(connection)
                await connection.run_sync(Base.metadata.drop_all)
                await connection.run_sync(Base.metadata.create_all)
            ci_factory = async_sessionmaker(ci_engine, expire_on_commit=False)
            async with ci_factory() as session:
                yield session
            async with ci_engine.begin() as connection:
                await assert_disposable_test_database(connection)
                await connection.run_sync(Base.metadata.drop_all)
        finally:
            await ci_engine.dispose()
        return
    database_url = os.environ.get("APPEALS_ISOLATED_TEST_DATABASE_URL")
    if not database_url:
        raise RuntimeError("Set APPEALS_ISOLATED_TEST_DATABASE_URL to the disposable test database")
    _verify_isolated_appeals_target(database_url)
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            await _verify_appeals_test_identity(connection, database_url)
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            yield session
        async with engine.begin() as connection:
            await _verify_appeals_test_identity(connection, database_url)
            await connection.run_sync(Base.metadata.drop_all)
    finally:
        await engine.dispose()


@pytest.fixture
async def other_client(
    authed_client_factory: Callable[..., httpx.AsyncClient], other_driver: User
) -> AsyncGenerator[httpx.AsyncClient]:
    async with authed_client_factory(app, other_driver) as c:
        yield c


async def upload(
    client: httpx.AsyncClient, data: bytes = PNG, content_type: str = "image/png"
) -> httpx.Response:
    return await client.post("/v1/appeals", files={"file": ("ticket", data, content_type)})


FIELDS_BODY = {
    "ticket_number": "12345678",
    "authority": "tel_aviv",
    "violation_date": "2026-11-20",
    "violation_time": "17:28",
    "violation_reason": "\u05d7\u05e0\u05d9\u05d4 \u05d1\u05d0\u05d6\u05d5\u05e8 \u05d0\u05d3\u05d5\u05dd \u05dc\u05d1\u05df",
    "violation_code": "\u05e1\u05e2\u05d9\u05e3 122 \u05d0. (\u05d1)",
    "vehicle_plate": "1234567",
    "location": "\u05e8\u05d7\u05d5\u05d1 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3 100",
    "amount": "250",
    "inspector_note": "\u05d4\u05e2\u05e8\u05ea \u05e4\u05e7\u05d7 \u05dc\u05d3\u05d5\u05d2\u05de\u05d4",
    "payment_deadline": "2027-01-31",
}

ANSWERS_BODY = {
    "ground": "signage_unclear",
    "facts": "\u05d4\u05ea\u05de\u05e8\u05d5\u05e8 \u05d4\u05d9\u05d4 \u05de\u05d5\u05e1\u05ea\u05e8 \u05e2\u05dc \u05d9\u05d3\u05d9 \u05e2\u05e0\u05e4\u05d9 \u05e2\u05e5 \u05d5\u05dc\u05d0 \u05e0\u05e8\u05d0\u05d4 \u05de\u05d4\u05de\u05e7\u05d5\u05dd \u05e9\u05d1\u05d5 \u05d7\u05e0\u05d9\u05ea\u05d9.",
    "evidence": "\u05e6\u05d9\u05dc\u05d5\u05dd \u05e9\u05dc \u05d4\u05ea\u05de\u05e8\u05d5\u05e8 \u05d4\u05de\u05d5\u05e1\u05ea\u05e8",
    "responses": {
        "sign_visible": "no",
        "sign_obstructed": "yes",
        "restriction_clear": "no",
        "sign_photos": "yes",
    },
}


async def to_draft(client: httpx.AsyncClient, data: bytes = PNG) -> dict[str, Any]:
    resp = await upload(client, data)
    assert resp.status_code == 201, resp.text
    aid = resp.json()["id"]
    assert (await client.put(f"/v1/appeals/{aid}/fields", json=FIELDS_BODY)).status_code == 200
    assert (await client.put(f"/v1/appeals/{aid}/answers", json=ANSWERS_BODY)).status_code == 200
    resp = await client.post(f"/v1/appeals/{aid}/drafts")
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


def fill_placeholders(body: str) -> str:
    return body.replace(
        "[\u05e9\u05dd \u05de\u05dc\u05d0]",
        "\u05d9\u05e9\u05e8\u05d0\u05dc \u05d9\u05e9\u05e8\u05d0\u05dc\u05d9",
    ).replace(
        "[\u05de\u05e1\u05e4\u05e8 \u05ea\u05e2\u05d5\u05d3\u05ea \u05d6\u05d4\u05d5\u05ea]",
        "000000018",
    )


async def to_approved(client: httpx.AsyncClient, data: bytes = PNG) -> dict[str, Any]:
    appeal = await to_draft(client, data)
    aid = appeal["id"]
    resp = await client.put(
        f"/v1/appeals/{aid}/drafts/current",
        json={"body": fill_placeholders(appeal["draft"]["body"])},
    )
    assert resp.status_code == 200, resp.text
    draft = resp.json()["draft"]
    resp = await client.post(
        f"/v1/appeals/{aid}/approve",
        json={"draft_id": draft["id"], "text_hash": draft["text_hash"]},
    )
    assert resp.status_code == 200, resp.text
    return dict(resp.json())
