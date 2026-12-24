import importlib

import pytest

from services.shared.config import DEV_JWT_SECRET, Settings, check_production_settings

_GOOD = {
    "ENV": "prod",
    "JWT_SECRET": "example-unit-test-signing-secret-with-32-bytes",
    "INTERNAL_API_KEY": "k",
    "DEMO_LOT_ENABLED": "false",  # a local .env may turn it on
}


def _s(**over: str) -> Settings:
    return Settings.model_validate({**_GOOD, **over})


def test_dev_allows_defaults() -> None:
    check_production_settings(Settings(_env_file=None, ENV="dev", INTERNAL_API_KEY=""))


def test_prod_with_real_secrets_ok() -> None:
    check_production_settings(_s())


@pytest.mark.parametrize("secret", ["", DEV_JWT_SECRET, "change-me", "s" * 31, " " * 32])
def test_prod_rejects_unsafe_jwt_secret(secret: str) -> None:
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        check_production_settings(_s(JWT_SECRET=secret))


@pytest.mark.parametrize("key", ["", " ", "CHANGE_ME", "change-me"])
def test_prod_rejects_default_internal_key(key: str) -> None:
    with pytest.raises(RuntimeError, match="INTERNAL_API_KEY"):
        check_production_settings(_s(INTERNAL_API_KEY=key))


@pytest.mark.parametrize(
    "module",
    [
        "services.user_service.main",
        "services.public_lots_service.main",
        "services.marketplace_service.main",
        "services.ai_service.main",
        "services.appeals_service.main",
        "services.cv_edge_service.main",
    ],
)
def test_every_service_refuses_to_start_unsafe(
    monkeypatch: pytest.MonkeyPatch, module: str
) -> None:
    from services.shared.config import settings

    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "JWT_SECRET", DEV_JWT_SECRET)
    with pytest.raises(RuntimeError):
        importlib.reload(importlib.import_module(module))


def test_env_defaults_to_prod(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENV", raising=False)
    assert Settings(_env_file=None).ENV == "prod"  # type: ignore[call-arg]


def test_guard_message_points_developers_at_env_dev() -> None:
    with pytest.raises(RuntimeError, match="ENV=dev"):
        check_production_settings(_s(JWT_SECRET=""))


@pytest.mark.parametrize("env", ["prod", "staging", ""])
def test_demo_lot_is_refused_outside_development(env: str) -> None:
    with pytest.raises(RuntimeError, match="DEMO_LOT_ENABLED"):
        check_production_settings(_s(ENV=env, DEMO_LOT_ENABLED="true"))


def test_demo_lot_is_allowed_in_development() -> None:
    check_production_settings(_s(ENV="dev", DEMO_LOT_ENABLED="true"))
