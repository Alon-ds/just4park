import json
import os
from datetime import UTC, datetime, timedelta

import pytest

from scripts.aws_routing_credentials import (
    CredentialDocumentError,
    atomic_replace_credentials,
    parse_credential_document,
    should_refresh,
)
from scripts.refresh_aws_routing_credentials import _next_retry, refresh_credentials

NOW = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


def credential_document(expiration: datetime) -> dict[str, object]:
    return {
        "Version": 1,
        "AccessKeyId": "test-access",
        "SecretAccessKey": "test-secret",
        "SessionToken": "test-token",
        "Expiration": expiration.isoformat(),
    }


def test_refreshes_before_short_lived_credentials_expire() -> None:
    current = credential_document(NOW + timedelta(minutes=8))

    assert should_refresh(current, now=NOW, refresh_before=timedelta(minutes=10))
    assert not should_refresh(
        credential_document(NOW + timedelta(minutes=20)),
        now=NOW,
        refresh_before=timedelta(minutes=10),
    )


def test_rejects_expired_or_incomplete_exported_credentials() -> None:
    with pytest.raises(CredentialDocumentError):
        parse_credential_document(credential_document(NOW - timedelta(seconds=1)), now=NOW)

    incomplete = credential_document(NOW + timedelta(minutes=10))
    incomplete.pop("SessionToken")
    with pytest.raises(CredentialDocumentError):
        parse_credential_document(incomplete, now=NOW)


def test_atomically_writes_valid_credentials_with_private_permissions(tmp_path) -> None:
    target = tmp_path / "routing-process.json"
    parsed = parse_credential_document(credential_document(NOW + timedelta(minutes=20)), now=NOW)

    changed = atomic_replace_credentials(target, parsed, now=NOW)

    assert changed is True
    written = json.loads(target.read_text())
    assert {key: value for key, value in written.items() if key != "Expiration"} == {
        key: value
        for key, value in credential_document(NOW + timedelta(minutes=20)).items()
        if key != "Expiration"
    }
    assert written["Expiration"] == "2026-12-09T09:20:00Z"
    assert os.stat(target).st_mode & 0o777 == 0o600
    assert list(tmp_path.iterdir()) == [target]


def test_never_replaces_a_valid_longer_lived_file_with_shorter_credentials(tmp_path) -> None:
    target = tmp_path / "routing-process.json"
    existing = credential_document(NOW + timedelta(minutes=30))
    target.write_text(json.dumps(existing))
    os.chmod(target, 0o600)
    shorter = parse_credential_document(credential_document(NOW + timedelta(minutes=20)), now=NOW)

    changed = atomic_replace_credentials(target, shorter, now=NOW)

    assert changed is False
    assert json.loads(target.read_text()) == existing


def test_refresh_requires_sts_identity_to_match_host_profile(tmp_path) -> None:
    target = tmp_path / "routing-process.json"
    existing = credential_document(NOW + timedelta(minutes=5))
    target.write_text(json.dumps(existing))
    os.chmod(target, 0o600)
    exported = credential_document(NOW + timedelta(minutes=40))
    replies = [
        {"Account": "111111111111", "Arn": "arn:aws:iam::111111111111:user/host"},
        exported,
        {"Account": "222222222222", "Arn": "arn:aws:iam::222222222222:user/other"},
    ]

    def fake_runner(*args, **kwargs):
        return type("Completed", (), {"returncode": 0, "stdout": json.dumps(replies.pop(0))})()

    with pytest.raises(CredentialDocumentError):
        refresh_credentials(
            target,
            profile="default",
            aws_executable="aws",
            runner=fake_runner,
            now=NOW,
        )

    assert json.loads(target.read_text()) == existing


def test_refresh_validates_exported_identity_then_atomically_updates(tmp_path) -> None:
    target = tmp_path / "routing-process.json"
    exported = credential_document(NOW + timedelta(minutes=40))
    identity = {"Account": "111111111111", "Arn": "arn:aws:iam::111111111111:user/host"}
    replies = [identity, exported, identity]
    commands = []

    def fake_runner(args, **kwargs):
        commands.append((args, kwargs))
        return type("Completed", (), {"returncode": 0, "stdout": json.dumps(replies.pop(0))})()

    result = refresh_credentials(
        target,
        profile="default",
        aws_executable="aws",
        runner=fake_runner,
        now=NOW,
    )

    assert result == "refreshed"
    assert len(commands) == 3
    assert commands[0][0][1:3] == ["sts", "get-caller-identity"]
    assert commands[1][0][1:3] == ["configure", "export-credentials"]
    assert commands[2][1]["env"]["AWS_SESSION_TOKEN"] == "test-token"
    assert json.loads(target.read_text())["Expiration"] == "2026-12-09T09:40:00Z"


def test_failed_upstream_login_uses_bounded_retry_backoff() -> None:
    first = _next_retry(1, NOW)
    later = _next_retry(8, NOW)

    assert first == NOW + timedelta(minutes=5)
    assert later == NOW + timedelta(hours=1)


def test_force_refreshes_a_still_valid_credential_file(tmp_path) -> None:
    target = tmp_path / "routing-process.json"
    target.write_text(json.dumps(credential_document(NOW + timedelta(minutes=30))))
    os.chmod(target, 0o600)
    exported = credential_document(NOW + timedelta(minutes=40))
    identity = {"Account": "111111111111", "Arn": "arn:aws:iam::111111111111:user/host"}
    replies = [identity, exported, identity]

    def fake_runner(args, **kwargs):
        return type("Completed", (), {"returncode": 0, "stdout": json.dumps(replies.pop(0))})()

    result = refresh_credentials(
        target,
        profile="default",
        aws_executable="aws",
        runner=fake_runner,
        now=NOW,
        force=True,
    )

    assert result == "refreshed"
    assert json.loads(target.read_text())["Expiration"] == "2026-12-09T09:40:00Z"
