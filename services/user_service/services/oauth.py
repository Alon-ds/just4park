from urllib.parse import urlencode

import httpx

from services.shared.config import settings
from services.shared.errors import AppError

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


def build_consent_url(state: str) -> str:
    """The Google consent page address for the sign-in, asking for the user's email, with the state
    value.
    """
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email",
        "state": state,
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def _upstream_error(message: str) -> AppError:
    """The 502 error used when Google's service fails."""
    return AppError("OAUTH_FAILED", message, 502)


async def exchange_code(code: str) -> dict[str, str]:
    """Exchange an auth code for Google identity: returns ``{"sub", "email"}``."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            token_resp = await client.post(
                TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                    "grant_type": "authorization_code",
                },
            )
            token_resp.raise_for_status()
            access_token = token_resp.json()["access_token"]
            info_resp = await client.get(
                USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}
            )
            info_resp.raise_for_status()
            info = info_resp.json()
            verified = info["email_verified"]
            if verified is False:
                raise AppError("OAUTH_FAILED", "Google email address is unverified", 403)
            sub, email = info["sub"], info["email"]
            if verified is not True or not isinstance(sub, str) or not sub.strip():
                raise ValueError("Invalid Google identity")
            if not isinstance(email, str) or not email.strip():
                raise ValueError("Invalid Google email")
            return {"sub": sub, "email": email}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise _upstream_error("Google sign-in failed") from exc
