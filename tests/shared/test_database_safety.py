import pytest

from tests.database_safety import _validate_test_database_name


def test_destructive_database_must_be_explicitly_approved() -> None:
    with pytest.raises(RuntimeError, match="Refusing destructive test fixture"):
        _validate_test_database_name("just4park_codex_test", None)


@pytest.mark.parametrize("database_name", ["just4park", "just4park_history", "test_db"])
def test_destructive_database_rejects_non_test_names(database_name: str) -> None:
    with pytest.raises(RuntimeError, match="Refusing destructive test fixture"):
        _validate_test_database_name(database_name, database_name)


def test_destructive_database_requires_exact_allowlist_match() -> None:
    with pytest.raises(RuntimeError, match="Refusing destructive test fixture"):
        _validate_test_database_name("just4park_codex_test", "just4park_test")


def test_destructive_database_accepts_explicit_disposable_name() -> None:
    _validate_test_database_name("just4park_codex_test", "just4park_codex_test")
