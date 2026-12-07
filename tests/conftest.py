import os
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from pathlib import Path

import httpx
import pytest
from dotenv import load_dotenv
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

import services.shared.models  # noqa: F401  (register all tables on Base.metadata)
from services.shared.auth import create_jwt
from services.shared.database import Base, get_session
from services.shared.models import User
from tests.database_safety import validate_database_identity, validate_test_database_url

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession]:
    if not TEST_DATABASE_URL:
        raise ValueError("TEST_DATABASE_URL must explicitly target the isolated test database")
    database_url = make_url(TEST_DATABASE_URL)
    validate_test_database_url(database_url)
    engine: AsyncEngine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT current_database(), current_user, current_setting('transaction_read_only')"
            )
        )
        actual_database, actual_user, read_only = result.one()
        validate_database_identity(
            expected_database=database_url.database or "",
            expected_user=database_url.username or "",
            actual_database=actual_database,
            actual_user=actual_user,
        )
        if read_only == "on":
            raise ValueError("TEST_DATABASE_URL connected to a read-only PostgreSQL session")
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
def async_client(
    db_session: AsyncSession,
) -> Callable[[FastAPI], httpx.AsyncClient]:
    """Factory: ``client = async_client(app)``; app's get_session uses the test session."""

    def make(app: FastAPI) -> httpx.AsyncClient:
        async def override() -> AsyncGenerator[AsyncSession]:
            yield db_session

        app.dependency_overrides[get_session] = override
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    return make


@pytest.fixture
def make_user(db_session: AsyncSession) -> Callable[..., Awaitable[User]]:
    """Factory: ``user = await make_user(roles=["admin"])``."""

    async def make(
        *,
        email: str | None = None,
        google_sub: str | None = None,
        roles: list[str] | None = None,
    ) -> User:
        suffix = uuid.uuid4().hex[:8]
        user = User(
            email=email or f"user-{suffix}@example.com",
            google_sub=google_sub or f"sub-{suffix}",
            roles=roles if roles is not None else ["driver"],
        )
        db_session.add(user)
        await db_session.commit()
        return user

    return make


@pytest.fixture
def auth_headers() -> Callable[[User], dict[str, str]]:
    def headers(user: User) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_jwt(user.id, list(user.roles))}"}

    return headers


@pytest.fixture
def authed_client_factory(
    async_client: Callable[[FastAPI], httpx.AsyncClient],
    auth_headers: Callable[[User], dict[str, str]],
) -> Callable[[FastAPI, User], httpx.AsyncClient]:
    """Factory: ``async with authed_client_factory(app, user) as client``."""

    def make(app: FastAPI, user: User) -> httpx.AsyncClient:
        client = async_client(app)
        client.headers.update(auth_headers(user))
        return client

    return make
