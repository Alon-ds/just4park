from sqlalchemy.engine import make_url

from tests.database_safety import validate_database_identity, validate_test_database_url


def test_local_test_url_accepts_only_approved_loopback_database() -> None:
    url = make_url("postgresql+asyncpg://j4p_test_runner:secret@127.0.0.1:5433/just4park_test")

    validate_test_database_url(
        url, environment="test", approved_database="just4park_test", ci=False
    )


def test_b14_rehearsal_test_url_requires_its_exact_isolated_profile() -> None:
    url = make_url(
        "postgresql+asyncpg://j4p_rds_rehearsal_runner@127.0.0.1:55483/"
        "j4p_rds_rehearsal_test_b14"
    )
    validate_test_database_url(
        url,
        environment="rds_migration_rehearsal",
        approved_database="j4p_rds_rehearsal_test_b14",
        ci=False,
    )
    for other in (
        make_url(
            "postgresql+asyncpg://j4p_rds_rehearsal_runner@127.0.0.1:55440/j4p_rds_rehearsal_test_b14"
        ),
        make_url("postgresql+asyncpg://postgres@127.0.0.1:55483/j4p_rds_rehearsal_test_b14"),
        make_url(
            "postgresql+asyncpg://j4p_rds_rehearsal_runner@192.168.1.5:55483/j4p_rds_rehearsal_test_b14"
        ),
    ):
        try:
            validate_test_database_url(
                other,
                environment="rds_migration_rehearsal",
                approved_database="j4p_rds_rehearsal_test_b14",
                ci=False,
            )
        except ValueError:
            continue
        raise AssertionError(
            "the B14 destructive test target must remain an exact loopback profile"
        )


def test_ci_test_url_uses_ci_database_and_dedicated_ci_role(monkeypatch) -> None:
    url = make_url(
        "postgresql+asyncpg://just4park_test_runner:secret@localhost:5432/just4park_test"
    )

    validate_test_database_url(url, environment="ci", approved_database="just4park_test", ci=True)

    monkeypatch.setenv("JUST4PARK_CI_TEST_DATABASE_PORT", "55477")
    isolated_url = make_url(
        "postgresql+asyncpg://just4park_test_runner:secret@127.0.0.1:55477/just4park_test"
    )
    validate_test_database_url(
        isolated_url, environment="ci", approved_database="just4park_test", ci=True
    )


def test_test_url_rejects_development_database() -> None:
    url = make_url("postgresql+asyncpg://postgres:secret@127.0.0.1:5433/just4park")

    try:
        validate_test_database_url(
            url, environment="test", approved_database="just4park_test", ci=False
        )
    except ValueError as exc:
        assert "test database" in str(exc)
    else:
        raise AssertionError("development database must be rejected for destructive tests")


def test_test_url_rejects_remote_host() -> None:
    url = make_url("postgresql+asyncpg://j4p_test_runner:secret@db.example.com/just4park_test")

    try:
        validate_test_database_url(
            url, environment="test", approved_database="just4park_test", ci=False
        )
    except ValueError as exc:
        assert "loopback" in str(exc)
    else:
        raise AssertionError("remote test database must be rejected")


def test_test_url_rejects_wrong_local_port() -> None:
    url = make_url("postgresql+asyncpg://j4p_test_runner:secret@127.0.0.1:55439/just4park_test")

    try:
        validate_test_database_url(
            url, environment="test", approved_database="just4park_test", ci=False
        )
    except ValueError as exc:
        assert "port" in str(exc)
    else:
        raise AssertionError("unapproved local database port must be rejected")


def test_test_url_rejects_unapproved_test_name_or_role() -> None:
    url = make_url("postgresql+asyncpg://postgres:secret@127.0.0.1:5433/example_test")

    try:
        validate_test_database_url(
            url, environment="test", approved_database="example_test", ci=False
        )
    except ValueError as exc:
        assert "just4park_test" in str(exc)
    else:
        raise AssertionError("an arbitrary *_test database must be rejected")

    url = make_url("postgresql+asyncpg://postgres:secret@127.0.0.1:5433/just4park_test")
    try:
        validate_test_database_url(
            url, environment="test", approved_database="just4park_test", ci=False
        )
    except ValueError as exc:
        assert "dedicated" in str(exc)
    else:
        raise AssertionError("the shared postgres role must be rejected")


def test_test_url_rejects_environment_mismatch_or_missing_approval() -> None:
    url = make_url("postgresql+asyncpg://j4p_test_runner:secret@127.0.0.1:5433/just4park_test")

    for environment, approved, ci in (
        ("development", "just4park_test", False),
        ("test", None, False),
        ("ci", "just4park_test", False),
    ):
        try:
            validate_test_database_url(
                url, environment=environment, approved_database=approved, ci=ci
            )
        except ValueError:
            continue
        raise AssertionError("mismatched classification or missing approval must be rejected")


def test_connected_database_identity_must_match_configured_database_and_role() -> None:
    try:
        validate_database_identity(
            expected_database="just4park_test",
            expected_user="j4p_test_runner",
            actual_database="just4park",
            actual_user="j4p_test_runner",
        )
    except ValueError as exc:
        assert "identity" in str(exc)
    else:
        raise AssertionError("unexpected database identity must be rejected")
