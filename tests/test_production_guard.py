import importlib

import pytest

from services.shared.config import DEV_JWT_SECRET, Settings, check_production_settings

_GOOD = {"ENV": "prod", "JWT_SECRET": "a-long-random-secret", "INTERNAL_API_KEY": "k"}


def _s(**over: str) -> Settings:
    return Settings(_env_file=None, **{**_GOOD, **over})  # type: ignore[call-arg]


def test_dev_allows_defaults() -> None:
    check_production_settings(Settings(_env_file=None, ENV="dev", INTERNAL_API_KEY=""))  # type: ignore[call-arg]


def test_prod_with_real_secrets_ok() -> None:
    check_production_settings(_s())


def test_prod_rejects_municipality_automation_flag() -> None:
    settings = _s()
    settings.MUNICIPALITY_AUTOMATION_ENABLED = True
    with pytest.raises(RuntimeError, match="MUNICIPALITY_AUTOMATION_ENABLED"):
        check_production_settings(settings)


def test_prod_rejects_final_submission_flag() -> None:
    settings = _s()
    settings.FINAL_SUBMISSION_ENABLED = True
    with pytest.raises(RuntimeError, match="FINAL_SUBMISSION_ENABLED"):
        check_production_settings(settings)


@pytest.mark.parametrize("secret", ["", DEV_JWT_SECRET])
def test_prod_rejects_unsafe_jwt_secret(secret: str) -> None:
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        check_production_settings(_s(JWT_SECRET=secret))


def test_prod_rejects_empty_internal_key() -> None:
    with pytest.raises(RuntimeError, match="INTERNAL_API_KEY"):
        check_production_settings(_s(INTERNAL_API_KEY=""))


@pytest.mark.parametrize(
    "module",
    [
        "services.user_service.main",
        "services.public_lots_service.main",
        "services.marketplace_service.main",
        "services.ai_service.main",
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
