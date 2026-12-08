import pytest

from services.shared import auth
from services.shared.config import DEV_JWT_SECRET, settings
from services.shared.errors import AppError


def test_dev_default_allowed_in_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "JWT_SECRET", DEV_JWT_SECRET)
    assert auth.verify_jwt(auth.create_jwt(user_id=_uid(), roles=["driver"]))


@pytest.mark.parametrize("secret", [DEV_JWT_SECRET, "", "change-me", "s" * 31, " " * 32])
def test_unsafe_secret_refused_outside_dev(monkeypatch: pytest.MonkeyPatch, secret: str) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "JWT_SECRET", secret)
    with pytest.raises(RuntimeError):
        auth.create_jwt(user_id=_uid(), roles=["driver"])
    with pytest.raises(RuntimeError):
        auth.verify_jwt("whatever")


def test_real_secret_allowed_in_prod(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "JWT_SECRET", "a" * 32)
    token = auth.create_jwt(user_id=_uid(), roles=["driver"])
    assert auth.verify_jwt(token)["roles"] == ["driver"]
    with pytest.raises(AppError):
        auth.verify_jwt("garbage")


def _uid():  # type: ignore[no-untyped-def]
    import uuid

    return uuid.uuid4()
