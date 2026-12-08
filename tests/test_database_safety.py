from sqlalchemy.engine import make_url

from tests.database_safety import validate_database_identity, validate_test_database_url


def test_test_database_url_accepts_local_test_database() -> None:
    url = make_url("postgresql+asyncpg://j4p_test:secret@127.0.0.1:55445/just4park_test")

    validate_test_database_url(url)


def test_test_database_url_rejects_production_database_name() -> None:
    url = make_url("postgresql+asyncpg://j4p_test:secret@127.0.0.1:55445/just4park")

    try:
        validate_test_database_url(url)
    except ValueError as exc:
        assert "_test" in str(exc)
    else:
        raise AssertionError("non-test database name must be rejected")


def test_test_database_url_rejects_remote_host() -> None:
    url = make_url("postgresql+asyncpg://j4p_test:secret@db.example.com/just4park_test")

    try:
        validate_test_database_url(url)
    except ValueError as exc:
        assert "local" in str(exc)
    else:
        raise AssertionError("remote database host must be rejected")


def test_test_database_url_rejects_shared_postgres_role() -> None:
    url = make_url("postgresql+asyncpg://postgres:secret@127.0.0.1/just4park_test")

    try:
        validate_test_database_url(url)
    except ValueError as exc:
        assert "j4p_test" in str(exc)
    else:
        raise AssertionError("shared postgres role must be rejected")


def test_database_identity_must_match_configured_database_and_role() -> None:
    try:
        validate_database_identity(
            expected_database="just4park_test",
            expected_user="j4p_test",
            actual_database="just4park",
            actual_user="j4p_test",
        )
    except ValueError as exc:
        assert "identity" in str(exc)
    else:
        raise AssertionError("unexpected database identity must be rejected")
