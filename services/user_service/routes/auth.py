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
from services.user_service.services.google_id_token import (
    GoogleKeys,
    get_google_keys,
    verify_google_id_token,
)

STATE_COOKIE = "oauth_state"
STATE_TTL_SECONDS = 600

router = APIRouter(prefix="/auth", tags=["auth"])


async def _upsert_google_user(session: AsyncSession, sub: str, email: str) -> User:
    stmt = (
        insert(User)
        .values(
            id=uuid.uuid4(),
            google_sub=sub,
            email=email,
            roles=["driver"],
            routine_consent=False,
        )
        .on_conflict_do_update(index_elements=[User.google_sub], set_={"email": email})
        .returning(User)
    )
    user = (await session.execute(stmt, execution_options={"populate_existing": True})).scalar_one()
    await session.commit()
    return user


@router.get("/google")
async def google_login() -> RedirectResponse:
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
    expected = request.cookies.get(STATE_COOKIE)
    if not state or not expected or not secrets.compare_digest(state, expected):
        raise AppError("OAUTH_STATE_INVALID", "Invalid or missing OAuth state", 400)
    profile = await oauth.exchange_code(code)
    user = await _upsert_google_user(session, profile["sub"], profile["email"])
    response.delete_cookie(STATE_COOKIE)
    return {
        "access_token": create_jwt(user.id, list(user.roles)),
        "token_type": "bearer",
    }


class GoogleIdTokenLogin(BaseModel):
    id_token: str = Field(min_length=20, max_length=4096)
    # Random value the app put into the sign-in request; it must come back inside the signed token.
    nonce: str = Field(min_length=16, max_length=256)


@router.post("/google/id-token")
async def google_id_token_login(
    body: GoogleIdTokenLogin,
    session: AsyncSession = Depends(get_session),
    keys: GoogleKeys = Depends(get_google_keys),
) -> dict[str, str]:
    """Sign-in for the native apps: verify the Google ID token, then issue the usual access token."""
    client_ids = frozenset(
        part.strip() for part in settings.GOOGLE_MOBILE_CLIENT_IDS.split(",") if part.strip()
    )
    identity = await verify_google_id_token(
        body.id_token, client_ids=client_ids, nonce=body.nonce, keys=keys
    )
    user = await _upsert_google_user(session, identity.sub, identity.email)
    return {"access_token": create_jwt(user.id, list(user.roles)), "token_type": "bearer"}


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> User:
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
