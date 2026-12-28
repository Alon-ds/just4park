import ssl
from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from services.shared.config import settings


def database_connect_args() -> dict[str, object]:
    """Build verified asyncpg options from protected runtime files."""
    connect_args: dict[str, object] = {}
    if settings.DATABASE_SSL_CA:
        context = ssl.create_default_context(cafile=settings.DATABASE_SSL_CA)
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        connect_args["ssl"] = context
    if settings.DATABASE_PASSWORD_FILE:
        if make_url(settings.DATABASE_URL).password is not None:
            raise RuntimeError(
                "DATABASE_URL must not contain a password when a password file is configured"
            )
        password = Path(settings.DATABASE_PASSWORD_FILE).read_text(encoding="utf-8").strip()
        if not password:
            raise RuntimeError("database password file is empty")
        connect_args["password"] = password
    return connect_args


engine = create_async_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=settings.DATABASE_POOL_SIZE,
    max_overflow=settings.DATABASE_MAX_OVERFLOW,
    connect_args=database_connect_args(),
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base class of all database models (SQLAlchemy declarative base)."""

    pass


async def get_session() -> AsyncGenerator[AsyncSession]:
    """FastAPI dependency that gives a database session for the request and closes it afterwards."""
    async with SessionLocal() as session:
        yield session
