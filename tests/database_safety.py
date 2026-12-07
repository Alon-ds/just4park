from sqlalchemy.engine import URL

_LOCAL_TEST_HOSTS = {"localhost", "127.0.0.1", "::1"}


def validate_test_database_url(url: URL) -> None:
    """Fail closed unless destructive test fixtures target a local *_test database."""
    host = (url.host or "").lower()
    database = (url.database or "").lower()
    if host not in _LOCAL_TEST_HOSTS:
        raise ValueError("test database host must be local")
    if not database.endswith("_test"):
        raise ValueError("test database name must end with _test")
    if url.username != "j4p_test":
        raise ValueError("test database URL must use the dedicated j4p_test role")


def validate_database_identity(
    *, expected_database: str, expected_user: str, actual_database: str, actual_user: str
) -> None:
    """Ensure the connected PostgreSQL identity matches the protected test URL."""
    if actual_database != expected_database or actual_user != expected_user:
        raise ValueError("connected PostgreSQL identity does not match TEST_DATABASE_URL")
