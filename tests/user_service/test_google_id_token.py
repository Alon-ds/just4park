import base64
import json
import time
from collections.abc import AsyncGenerator, Callable
from typing import Any

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwk, jwt
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.shared.auth import verify_jwt
from services.shared.config import settings
from services.shared.errors import AppError
from services.shared.models import User
from services.user_service.main import app
from services.user_service.services import google_id_token as gid
from services.user_service.services.google_id_token import GoogleKeys, verify_google_id_token

CLIENT_ID = "ios-client.apps.googleusercontent.com"
OTHER_CLIENT_ID = "android-client.apps.googleusercontent.com"
NONCE = "n" * 24
KID = "test-key-1"


def _make_key() -> tuple[str, dict[str, Any]]:
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    public = jwk.construct(public_pem, "RS256").to_dict()
    return pem, {**public, "kid": KID, "alg": "RS256", "use": "sig"}


PRIVATE_PEM, PUBLIC_JWK = _make_key()
OTHER_PRIVATE_PEM, _ = _make_key()


def claims(**overrides: Any) -> dict[str, Any]:
    now = int(time.time())
    base: dict[str, Any] = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "google-sub-1",
        "email": "driver@example.com",
        "email_verified": True,
        "nonce": NONCE,
        "iat": now,
        "exp": now + 600,
    }
    return {**base, **overrides}


def sign(payload: dict[str, Any], pem: str = PRIVATE_PEM, kid: str | None = KID) -> str:
    headers = {"kid": kid} if kid else {}
    return jwt.encode(payload, pem, algorithm="RS256", headers=headers)


class FakeGoogle:
    def __init__(self, jwks: dict[str, Any] | None = None, status: int = 200) -> None:
        self.fetches = 0
        self.jwks = jwks if jwks is not None else {"keys": [PUBLIC_JWK]}
        self.status = status

    def keys(self) -> GoogleKeys:
        def handler(request: httpx.Request) -> httpx.Response:
            self.fetches += 1
            return httpx.Response(
                self.status, json=self.jwks, headers={"cache-control": "public, max-age=3600"}
            )

        return GoogleKeys(transport=httpx.MockTransport(handler))


async def verify(token: str, keys: GoogleKeys, nonce: str = NONCE) -> gid.GoogleIdentity:
    return await verify_google_id_token(
        token, client_ids=frozenset({CLIENT_ID, OTHER_CLIENT_ID}), nonce=nonce, keys=keys
    )


async def rejected(token: str, keys: GoogleKeys, nonce: str = NONCE) -> AppError:
    with pytest.raises(AppError) as exc:
        await verify(token, keys, nonce)
    return exc.value


async def test_valid_token_returns_the_identity() -> None:
    identity = await verify(sign(claims()), FakeGoogle().keys())
    assert identity == gid.GoogleIdentity(sub="google-sub-1", email="driver@example.com")


async def test_audience_may_be_a_list_and_email_verified_may_be_the_string_true() -> None:
    token = sign(claims(aud=["other", OTHER_CLIENT_ID], email_verified="true"))
    assert (await verify(token, FakeGoogle().keys())).sub == "google-sub-1"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "someone-elses-client"},
        {"aud": ["a", "b"]},
        {"iss": "https://evil.example.com"},
        {"exp": int(time.time()) - 3600},
        {"nonce": "different-nonce-value-12345"},
        {"sub": ""},
        {"email": ""},
    ],
)
async def test_rejects_tokens_that_are_not_for_this_app_or_not_valid(
    overrides: dict[str, Any],
) -> None:
    error = await rejected(sign(claims(**overrides)), FakeGoogle().keys())
    assert (error.status, error.code) == (401, "GOOGLE_TOKEN_INVALID")


async def test_rejects_a_token_without_a_nonce() -> None:
    payload = claims()
    del payload["nonce"]
    assert (await rejected(sign(payload), FakeGoogle().keys())).status == 401


@pytest.mark.parametrize("verified", [False, None, "false", 1])
async def test_rejects_an_unverified_email(verified: Any) -> None:
    error = await rejected(sign(claims(email_verified=verified)), FakeGoogle().keys())
    assert error.status == 403


async def test_rejects_a_token_signed_with_another_key() -> None:
    error = await rejected(sign(claims(), pem=OTHER_PRIVATE_PEM), FakeGoogle().keys())
    assert (error.status, error.code) == (401, "GOOGLE_TOKEN_INVALID")


async def test_rejects_hs256_signed_with_the_public_key_material() -> None:
    forged = jwt.encode(claims(), json.dumps(PUBLIC_JWK), algorithm="HS256", headers={"kid": KID})
    assert (await rejected(forged, FakeGoogle().keys())).status == 401


async def test_rejects_alg_none_and_garbage() -> None:
    def b64(data: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    unsigned = f"{b64({'alg': 'none', 'kid': KID, 'typ': 'JWT'})}.{b64(claims())}."
    for token in (unsigned, "not-a-jwt", "a.b.c"):
        assert (await rejected(token, FakeGoogle().keys())).status == 401


async def test_rejects_an_unknown_key_id_and_refreshes_keys_at_most_once_a_minute() -> None:
    google = FakeGoogle()
    keys = google.keys()
    unknown = sign(claims(), kid="rotated-away")
    for _ in range(5):
        assert (await rejected(unknown, keys)).status == 401
    assert google.fetches == 1


async def test_keys_are_cached_between_verifications() -> None:
    google = FakeGoogle()
    keys = google.keys()
    for _ in range(3):
        await verify(sign(claims()), keys)
    assert google.fetches == 1


async def test_unavailable_when_no_client_ids_are_configured() -> None:
    with pytest.raises(AppError) as exc:
        await verify_google_id_token(
            sign(claims()), client_ids=frozenset(), nonce=NONCE, keys=FakeGoogle().keys()
        )
    assert (exc.value.status, exc.value.code) == (503, "GOOGLE_LOGIN_UNAVAILABLE")


@pytest.mark.parametrize("google", [FakeGoogle(status=500), FakeGoogle(jwks={"keys": []})])
async def test_unavailable_when_google_keys_cannot_be_loaded(google: FakeGoogle) -> None:
    error = await rejected(sign(claims()), google.keys())
    assert (error.status, error.code) == (503, "GOOGLE_LOGIN_UNAVAILABLE")


# ---- endpoint ---------------------------------------------------------------------------------


@pytest.fixture
def google_override(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(settings, "GOOGLE_MOBILE_CLIENT_IDS", f" {CLIENT_ID} , ")
    google = FakeGoogle()
    app.dependency_overrides[gid.get_google_keys] = google.keys
    # One key cache for the whole test, not one per request.
    keys = google.keys()
    app.dependency_overrides[gid.get_google_keys] = lambda: keys
    yield google
    app.dependency_overrides.pop(gid.get_google_keys, None)


@pytest.fixture
async def client(
    async_client: Callable[[object], httpx.AsyncClient], google_override: Any
) -> AsyncGenerator[httpx.AsyncClient]:
    async with async_client(app) as c:
        yield c


def body(token: str, nonce: str = NONCE) -> dict[str, str]:
    return {"id_token": token, "nonce": nonce}


async def test_endpoint_signs_in_a_new_google_user(
    client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    resp = await client.post("/auth/google/id-token", json=body(sign(claims())))
    assert resp.status_code == 200
    token = resp.json()
    assert token["token_type"] == "bearer"
    assert verify_jwt(token["access_token"])["roles"] == ["driver"]
    user = (
        await db_session.execute(select(User).where(User.google_sub == "google-sub-1"))
    ).scalar_one()
    assert user.email == "driver@example.com"


async def test_endpoint_reuses_the_account_and_updates_the_email(
    client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await client.post("/auth/google/id-token", json=body(sign(claims())))
    resp = await client.post(
        "/auth/google/id-token", json=body(sign(claims(email="new@example.com")))
    )
    assert resp.status_code == 200
    users = (
        (await db_session.execute(select(User).where(User.google_sub == "google-sub-1")))
        .scalars()
        .all()
    )
    assert [u.email for u in users] == ["new@example.com"]


async def test_the_issued_token_works_on_the_profile_route(client: httpx.AsyncClient) -> None:
    token = (await client.post("/auth/google/id-token", json=body(sign(claims())))).json()[
        "access_token"
    ]
    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "driver@example.com"


async def test_endpoint_rejects_a_bad_token_without_creating_a_user(
    client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    before = (await db_session.execute(select(func.count()).select_from(User))).scalar_one()
    resp = await client.post("/auth/google/id-token", json=body(sign(claims(aud="other"))))
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "GOOGLE_TOKEN_INVALID"
    after = (await db_session.execute(select(func.count()).select_from(User))).scalar_one()
    assert after == before


async def test_endpoint_is_off_until_client_ids_are_configured(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "GOOGLE_MOBILE_CLIENT_IDS", "")
    resp = await client.post("/auth/google/id-token", json=body(sign(claims())))
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "GOOGLE_LOGIN_UNAVAILABLE"


@pytest.mark.parametrize(
    "payload",
    [{}, {"id_token": "short", "nonce": NONCE}, {"id_token": "x" * 30, "nonce": "short"}],
)
async def test_endpoint_validates_the_request_body(
    client: httpx.AsyncClient, payload: dict[str, str]
) -> None:
    assert (await client.post("/auth/google/id-token", json=payload)).status_code == 422
