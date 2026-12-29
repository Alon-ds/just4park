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
    AsyncConnection,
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

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/just4park_test",
)
DESTRUCTIVE_TEST_DATABASE = os.environ.get("JUST4PARK_ALLOW_DESTRUCTIVE_TESTS")


def _test_environment() -> tuple[str, bool]:
    is_ci = os.environ.get("CI", "").lower() == "true"
    configured = os.environ.get("JUST4PARK_DATABASE_CLASS", "")
    if configured == "rds_migration_rehearsal" and not is_ci:
        return configured, False
    expected = "ci" if is_ci else "test"
    if configured != expected:
        raise RuntimeError(
            f"Refusing destructive test fixture: expected JUST4PARK_DATABASE_CLASS={expected}."
        )
    return expected, is_ci


def _test_database_connect_args() -> dict[str, str]:
    """Read a protected isolated-test password without placing it in the URL."""
    password_file = os.environ.get("TEST_DATABASE_PASSWORD_FILE")
    if not password_file:
        return {}
    if make_url(TEST_DATABASE_URL).password is not None:
        raise RuntimeError("TEST_DATABASE_URL must omit its password when a password file is set")
    path = Path(password_file)
    if not path.is_file() or path.stat().st_mode & 0o077:
        raise RuntimeError("test database password file must be a protected local file")
    password = path.read_text(encoding="utf-8").strip()
    if not password:
        raise RuntimeError("test database password file is empty")
    return {"password": password}


def _validate_test_url_configuration() -> tuple[str, bool]:
    environment, is_ci = _test_environment()
    url = make_url(TEST_DATABASE_URL)
    validate_test_database_url(
        url,
        environment=environment,
        approved_database=DESTRUCTIVE_TEST_DATABASE,
        ci=is_ci,
    )
    return environment, is_ci


async def assert_disposable_test_database(connection: AsyncConnection) -> None:
    """Require an explicitly approved, non-production database owned by a limited role."""
    environment, is_ci = _validate_test_url_configuration()
    parsed_url = make_url(TEST_DATABASE_URL)
    database_name = parsed_url.database or ""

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
    actual_database, current_user, is_superuser, database_owner, server_address, server_port = row
    validate_database_identity(
        expected_database=database_name,
        expected_user=parsed_url.username or "",
        actual_database=actual_database,
        actual_user=current_user,
    )

    from scripts.db.database_target_guard import (
        RDS_B14_INTEGRATION_TEST,
        MigrationTarget,
        current_git_branch,
        expected_source_revision,
        inspect_compose_postgres,
        validate_test_target,
    )

    root = Path(__file__).resolve().parent.parent
    compose = (
        None
        if is_ci
        else inspect_compose_postgres(
            RDS_B14_INTEGRATION_TEST[3]
            if environment == "rds_migration_rehearsal"
            else "just4park-postgres-1"
        )
    )
    target = MigrationTarget(
        environment=environment,
        url_host=parsed_url.host or "",
        url_port=parsed_url.port,
        url_database=database_name,
        url_username=parsed_url.username or "",
        database_name=actual_database,
        database_user=current_user,
        server_address=server_address or "",
        server_port=server_port,
        git_revision=expected_source_revision(root),
        schema_revision=None,
        known_schema_revisions=frozenset(),
        compose=compose,
        git_branch=current_git_branch(root),
        is_superuser=is_superuser,
        database_owner=database_owner,
    )
    validate_test_target(
        target,
        repository_root=root,
        approved_database=DESTRUCTIVE_TEST_DATABASE,
        ci=is_ci,
    )


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession]:
    _validate_test_url_configuration()
    engine: AsyncEngine = create_async_engine(
        TEST_DATABASE_URL, connect_args=_test_database_connect_args()
    )
    async with engine.begin() as conn:
        await assert_disposable_test_database(conn)
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    async with engine.begin() as conn:
        await assert_disposable_test_database(conn)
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
