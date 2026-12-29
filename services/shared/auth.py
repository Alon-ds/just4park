import hmac
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import ExpiredSignatureError, JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.config import check_jwt_secret, settings
from services.shared.database import get_session
from services.shared.errors import FORBIDDEN, AppError
from services.shared.models import User

ALGORITHM = "HS256"
UNAUTHENTICATED = "UNAUTHENTICATED"
TOKEN_EXPIRED = "TOKEN_EXPIRED"
TOKEN_INVALID = "TOKEN_INVALID"

_bearer = HTTPBearer(auto_error=False)
_WWW_AUTH = {"WWW-Authenticate": "Bearer"}


def _secret() -> str:
    """The JWT signing secret from the settings, after checking that it is safe for the current
    environment.
    """
    check_jwt_secret(settings)
    return settings.JWT_SECRET


def require_internal_key(x_internal_key: str | None = Header(default=None)) -> None:
    """Service-to-service calls (GIS Lambda, cv-edge-service) carry the shared internal key."""
    expected = settings.INTERNAL_API_KEY
    if (
        not expected
        or not x_internal_key
        or not hmac.compare_digest(x_internal_key.encode(), expected.encode())
    ):
        raise AppError(UNAUTHENTICATED, "Invalid internal key", 401)


def create_jwt(
    user_id: uuid.UUID, roles: list[str], expires_delta: timedelta = timedelta(hours=24)
) -> str:
    """Create a signed token for a user, holding the user id, the roles, and the issue and expiry
    times (24 hours by default).
    """
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "roles": roles, "iat": now, "exp": now + expires_delta}
    return jwt.encode(claims, _secret(), algorithm=ALGORITHM)


def verify_jwt(token: str) -> dict[str, Any]:
    """Check a token's signature and expiry and return its claims. An expired token gives
    TOKEN_EXPIRED and any other invalid token gives TOKEN_INVALID, both with status 401.
    """
    secret = _secret()
    try:
        return jwt.decode(token, secret, algorithms=[ALGORITHM], options={"require_exp": True})
    except ExpiredSignatureError as exc:
        raise AppError(TOKEN_EXPIRED, "Token has expired", 401, headers=_WWW_AUTH) from exc
    except JWTError as exc:
        raise AppError(TOKEN_INVALID, "Token is invalid", 401, headers=_WWW_AUTH) from exc


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> User:
    """FastAPI dependency: read the bearer token from the request, verify it, and load the user
    from the database. A missing token, an invalid token or a deleted user gives 401.
    """
    if credentials is None:
        raise AppError(UNAUTHENTICATED, "Authentication required", 401, headers=_WWW_AUTH)
    payload = verify_jwt(credentials.credentials)
    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except ValueError as exc:
        raise AppError(TOKEN_INVALID, "Token is invalid", 401, headers=_WWW_AUTH) from exc
    user = await session.get(User, user_id)
    if user is None:
        raise AppError(UNAUTHENTICATED, "User no longer exists", 401, headers=_WWW_AUTH)
    return user


async def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_session),
) -> User | None:
    """Resolve a valid bearer token when supplied; allow public routes to omit it."""
    if credentials is None:
        return None
    payload = verify_jwt(credentials.credentials)
    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except ValueError as exc:
        raise AppError(TOKEN_INVALID, "Token is invalid", 401, headers=_WWW_AUTH) from exc
    user = await session.get(User, user_id)
    if user is None:
        raise AppError(UNAUTHENTICATED, "User no longer exists", 401, headers=_WWW_AUTH)
    return user


def require_role(role: str) -> Callable[..., Awaitable[User]]:
    """Build a FastAPI dependency that only lets users with the given role through; others get 403."""

    async def dependency(user: User = Depends(get_current_user)) -> User:
        """Return the signed-in user if they have the required role; otherwise raise 403."""
        if role not in user.roles:
            raise AppError(FORBIDDEN, f"Requires role '{role}'", 403)
        return user

    return dependency
