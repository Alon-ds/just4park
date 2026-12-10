from pathlib import Path
from ssl import CERT_REQUIRED
from types import SimpleNamespace

import pytest

from services.shared import database
from services.shared.config import settings


def test_database_connect_args_loads_password_from_file_without_url_password(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    password_file = tmp_path / "database-password"
    password_file.write_text("runtime-only-password\n", encoding="utf-8")
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+asyncpg://app@db.example/just4park")
    monkeypatch.setattr(settings, "DATABASE_PASSWORD_FILE", str(password_file))
    monkeypatch.setattr(settings, "DATABASE_SSL_CA", "")

    assert database.database_connect_args() == {"password": "runtime-only-password"}


def test_database_connect_args_rejects_password_embedded_in_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    password_file = tmp_path / "database-password"
    password_file.write_text("runtime-only-password\n", encoding="utf-8")
    monkeypatch.setattr(
        settings,
        "DATABASE_URL",
        "postgresql+asyncpg://app:embedded-password@db.example/just4park",
    )
    monkeypatch.setattr(settings, "DATABASE_PASSWORD_FILE", str(password_file))
    monkeypatch.setattr(settings, "DATABASE_SSL_CA", "")

    with pytest.raises(RuntimeError, match="must not contain a password"):
        database.database_connect_args()


def test_database_connect_args_creates_hostname_verifying_tls_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = SimpleNamespace(check_hostname=False, verify_mode=None)
    calls: list[str] = []
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+asyncpg://app@db.example/just4park")
    monkeypatch.setattr(settings, "DATABASE_PASSWORD_FILE", "")
    monkeypatch.setattr(settings, "DATABASE_SSL_CA", "/run/certs/rds-global-bundle.pem")
    monkeypatch.setattr(
        database.ssl,
        "create_default_context",
        lambda *, cafile: calls.append(cafile) or context,
    )

    result = database.database_connect_args()

    assert calls == ["/run/certs/rds-global-bundle.pem"]
    assert result == {"ssl": context}
    assert context.check_hostname is True
    assert context.verify_mode == CERT_REQUIRED
