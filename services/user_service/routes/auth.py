import secrets
import uuid

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.auth import create_jwt, get_current_user
from services.shared.config import settings
from services.shared.database import get_session
from services.shared.errors import NOT_FOUND, AppError
from services.shared.models import User
from services.shared.schemas.user import UserOut
from services.user_service.services import oauth

STATE_COOKIE = "oauth_state"
STATE_TTL_SECONDS = 600

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/google")
async def google_login() -> RedirectResponse:
    """Start the Google sign-in: create a random state value, keep it in a short-lived cookie
    (HTTP-only, secure outside dev), and redirect the browser to Google's consent page.
    """
    state = secrets.token_urlsafe(32)
    response = RedirectResponse(oauth.build_consent_url(state))
    response.set_cookie(
        STATE_COOKIE,
        state,
        max_age=STATE_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=settings.ENV != "dev",
    )
    return response


@router.get("/google/callback")
async def google_callback(
    request: Request,
    response: Response,
    code: str,
    state: str | None = None,
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    """Finish the Google sign-in. The state value from Google must equal the cookie (otherwise
    400); the code is exchanged for the user's Google profile, the user is created (as a driver)
    or updated by their Google id, and a token is returned.
    """
    expected = request.cookies.get(STATE_COOKIE)
    if not state or not expected or not secrets.compare_digest(state, expected):
        raise AppError("OAUTH_STATE_INVALID", "Invalid or missing OAuth state", 400)
    profile = await oauth.exchange_code(code)
    stmt = (
        insert(User)
        .values(
            id=uuid.uuid4(),
            google_sub=profile["sub"],
            email=profile["email"],
            roles=["driver"],
            routine_consent=False,
        )
        .on_conflict_do_update(index_elements=[User.google_sub], set_={"email": profile["email"]})
        .returning(User)
    )
    user = (await session.execute(stmt, execution_options={"populate_existing": True})).scalar_one()
    await session.commit()
    response.delete_cookie(STATE_COOKIE)
    return {
        "access_token": create_jwt(user.id, list(user.roles)),
        "token_type": "bearer",
    }


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> User:
    """The signed-in user."""
    return user


@router.post("/me/become-host", response_model=UserOut)
async def become_host(
    user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> User:
    """Self-service host onboarding. Roles are read from the DB on every request (no new token)."""
    if "host" not in user.roles:
        user.roles = sorted({*user.roles, "host"})
        await session.commit()
        await session.refresh(user)
    return user


ALLOWED_DEV_ROLES = {"driver", "host"}


class DevLogin(BaseModel):
    """Request body of the development login: an email and the roles (driver by default)."""

    email: str = Field(min_length=3, max_length=254)
    roles: list[str] = Field(default_factory=lambda: ["driver"], min_length=1)


@router.post("/dev-login")
async def dev_login(body: DevLogin, session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    """Local-development login without Google. Only served when ENV == 'dev'."""
    if settings.ENV != "dev":
        raise AppError(NOT_FOUND, "Not Found", 404)
    roles = sorted(set(body.roles))
    if not set(roles) <= ALLOWED_DEV_ROLES:
        raise AppError("VALIDATION", "roles must be a subset of driver, host", 422)
    email = body.email.strip().lower()
    demo_roles = {
        **{f"host{i:02d}@just4park.test": ["host"] for i in range(1, 5)},
        **{f"driver{i:02d}@just4park.test": ["driver"] for i in range(1, 4)},
    }
    if email in demo_roles and roles != demo_roles[email]:
        raise AppError("VALIDATION", "roles do not match this demo account", 422)
    stmt = (
        insert(User)
        .values(
            id=uuid.uuid4(),
            google_sub=f"dev:{email}",
            email=email,
            roles=roles,
            routine_consent=False,
        )
        .on_conflict_do_update(index_elements=[User.google_sub], set_={"roles": roles})
        .returning(User)
    )
    user = (await session.execute(stmt, execution_options={"populate_existing": True})).scalar_one()
    await session.commit()
    return {
        "access_token": create_jwt(user.id, list(user.roles)),
        "token_type": "bearer",
    }
