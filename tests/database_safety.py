import os

from sqlalchemy.engine import URL

_PROTECTED_DATABASE_NAMES = {"just4park", "just4park_history", "test_db"}


def _validate_test_database_name(database_name: str, approved_database: str | None) -> None:
    """Permit destructive fixtures only for one explicitly approved *_test database."""
    normalized = database_name.lower()
    if (
        not approved_database
        or database_name != approved_database
        or normalized in _PROTECTED_DATABASE_NAMES
        or not normalized.endswith("_test")
    ):
        raise RuntimeError("Refusing destructive test fixture: database name is not approved")


_LOCAL_TEST_HOSTS = {"localhost", "127.0.0.1", "::1"}
_LOCAL_DATABASE = "just4park_test"
_LOCAL_ROLE = "j4p_test_runner"
_CI_ROLE = "just4park_test_runner"
_RDS_B14_TEST_DATABASE = "j4p_rds_rehearsal_test_b14"
_RDS_B14_TEST_ROLE = "j4p_rds_rehearsal_runner"


def validate_test_database_url(
    url: URL, *, environment: str, approved_database: str | None, ci: bool
) -> None:
    """Require the exact approved database, role, loopback port, and environment class."""
    host = (url.host or "").lower()
    database = (url.database or "").lower()
    if host not in _LOCAL_TEST_HOSTS:
        raise ValueError("test database host must be loopback")
    if environment == "rds_migration_rehearsal" and not ci:
        if approved_database != _RDS_B14_TEST_DATABASE or database != _RDS_B14_TEST_DATABASE:
            raise ValueError(
                "B14 destructive tests require explicit approval for their exact database"
            )
        if url.port != 55483:
            raise ValueError("B14 destructive tests require their dedicated loopback port")
        if url.username != _RDS_B14_TEST_ROLE:
            raise ValueError("B14 destructive tests require the restricted rehearsal role")
        return
    if approved_database != _LOCAL_DATABASE or database != _LOCAL_DATABASE:
        raise ValueError("test database must be explicitly approved as just4park_test")
    if environment == "test" and not ci:
        if url.port != 5433:
            raise ValueError("local test database port must be 5433")
        if url.username != _LOCAL_ROLE:
            raise ValueError("local test database URL must use the dedicated j4p_test_runner role")
        return
    if environment == "ci" and ci:
        try:
            ci_port = int(os.environ.get("JUST4PARK_CI_TEST_DATABASE_PORT", "5432"))
        except ValueError as exc:
            raise ValueError("CI test database port must be a valid TCP port") from exc
        if not 1024 <= ci_port <= 65535 or url.port != ci_port:
            raise ValueError(f"CI test database port must be {ci_port}")
        if url.username != _CI_ROLE:
            raise ValueError("CI test database URL must use the dedicated test runner role")
        return
    raise ValueError("test database environment classification is not approved")


def validate_database_identity(
    *, expected_database: str, expected_user: str, actual_database: str, actual_user: str
) -> None:
    """Ensure the connected PostgreSQL identity matches the protected test URL."""
    if actual_database != expected_database or actual_user != expected_user:
        raise ValueError("connected PostgreSQL identity does not match TEST_DATABASE_URL")
