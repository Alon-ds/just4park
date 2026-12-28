"""Verification of Google ID tokens obtained by the native mobile apps.

The app signs the user in with Google and sends the resulting ID token. The token is checked here
against Google's published signing keys, so nothing secret ships in the app and the audience must be
one of the client IDs configured for the mobile apps.
"""

import asyncio
import secrets
import time
from dataclasses import dataclass
from typing import Any

import httpx
from jose import JWTError, jwt

from services.shared.errors import AppError

GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})
TOKEN_INVALID = "GOOGLE_TOKEN_INVALID"
LOGIN_UNAVAILABLE = "GOOGLE_LOGIN_UNAVAILABLE"

DEFAULT_KEY_TTL_SECONDS = 3600
MIN_REFRESH_INTERVAL_SECONDS = 60
CLOCK_SKEW_SECONDS = 60


def invalid_token(message: str = "Google sign-in could not be verified") -> AppError:
    return AppError(TOKEN_INVALID, message, 401)


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str


class GoogleKeys:
    """Google's signing keys, cached, and refreshed at most once a minute when an unknown key id appears."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._keys: dict[str, dict[str, Any]] = {}
        self._expires_at = 0.0
        self._last_fetch = 0.0
        self._lock = asyncio.Lock()

    async def _fetch(self) -> None:
        async with httpx.AsyncClient(transport=self._transport, timeout=10) as client:
            response = await client.get(GOOGLE_JWKS_URL)
            response.raise_for_status()
            keys = {
                key["kid"]: key
                for key in response.json()["keys"]
                if key.get("kty") == "RSA" and key.get("alg", "RS256") == "RS256" and "kid" in key
            }
        if not keys:
            raise ValueError("no usable signing keys")
        max_age = DEFAULT_KEY_TTL_SECONDS
        for part in response.headers.get("cache-control", "").split(","):
            name, _, value = part.strip().partition("=")
            if name == "max-age" and value.isdigit():
                max_age = max(MIN_REFRESH_INTERVAL_SECONDS, int(value))
        now = time.monotonic()
        self._keys, self._expires_at, self._last_fetch = keys, now + max_age, now

    async def get(self, kid: str) -> dict[str, Any] | None:
        async with self._lock:
            now = time.monotonic()
            stale = now >= self._expires_at
            unknown = kid not in self._keys
            can_refresh = now - self._last_fetch >= MIN_REFRESH_INTERVAL_SECONDS
            if (stale or unknown) and (stale or can_refresh):
                try:
                    await self._fetch()
                except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
                    raise AppError(LOGIN_UNAVAILABLE, "Google sign-in is unavailable", 503) from exc
            return self._keys.get(kid)


_default_keys = GoogleKeys()


def get_google_keys() -> GoogleKeys:
    return _default_keys


def _email_verified(value: object) -> bool:
    # Google sends a boolean, but some tokens carry the string "true".
    return value is True or value == "true"


async def verify_google_id_token(
    id_token: str,
    *,
    client_ids: frozenset[str],
    nonce: str,
    keys: GoogleKeys,
) -> GoogleIdentity:
    if not client_ids:
        raise AppError(LOGIN_UNAVAILABLE, "Google sign-in is unavailable", 503)
    try:
        header = jwt.get_unverified_header(id_token)
    except JWTError:
        raise invalid_token() from None
    # Only Google's RS256 keys are accepted: never HS256 (key confusion) and never "none".
    kid = header.get("kid")
    if header.get("alg") != "RS256" or not isinstance(kid, str):
        raise invalid_token()
    key = await keys.get(kid)
    if key is None:
        raise invalid_token()
    try:
        claims = jwt.decode(
            id_token,
            key,
            algorithms=["RS256"],
            options={"verify_aud": False, "verify_at_hash": False, "leeway": CLOCK_SKEW_SECONDS},
        )
    except JWTError:
        raise invalid_token() from None

    audience = claims.get("aud")
    audiences = {audience} if isinstance(audience, str) else set(audience or [])
    if not audiences & client_ids:
        raise invalid_token("Google sign-in is not for this app")
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise invalid_token()
    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not secrets.compare_digest(token_nonce, nonce):
        raise invalid_token()
    if not _email_verified(claims.get("email_verified")):
        raise AppError(TOKEN_INVALID, "Google email address is unverified", 403)
    sub, email = claims.get("sub"), claims.get("email")
    if (
        not isinstance(sub, str)
        or not sub.strip()
        or not isinstance(email, str)
        or not email.strip()
    ):
        raise invalid_token()
    return GoogleIdentity(sub=sub, email=email)
