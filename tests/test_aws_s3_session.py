from __future__ import annotations

import os
import shlex
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from services.shared.aws_s3_session import create_s3_session, s3_credentials_status


def test_private_s3_session_uses_process_provider_and_refreshes_without_env_mutation(
    tmp_path: Path, monkeypatch
) -> None:
    counter = tmp_path / "calls.txt"
    process_script = tmp_path / "credential_process.py"
    process_script.write_text(
        "import json, pathlib\n"
        f"counter = pathlib.Path({str(counter)!r})\n"
        "calls = int(counter.read_text()) + 1 if counter.exists() else 1\n"
        "counter.write_text(str(calls))\n"
        "print(json.dumps({'Version': 1, 'AccessKeyId': f'test-key-{calls}', "
        "'SecretAccessKey': f'test-secret-{calls}', 'SessionToken': f'test-token-{calls}', "
        "'Expiration': ("
        "__import__('datetime').datetime.now(__import__('datetime').timezone.utc) "
        "+ __import__('datetime').timedelta(hours=1)).isoformat()}))\n",
        encoding="utf-8",
    )
    config_path = tmp_path / "routing-config"
    config_path.write_text(
        "[default]\ncredential_process = "
        f"{shlex.quote(sys.executable)} {shlex.quote(str(process_script))}\n",
        encoding="utf-8",
    )
    credentials_path = tmp_path / "empty-credentials"
    credentials_path.write_text("", encoding="utf-8")
    env_before = {
        name: os.environ.get(name)
        for name in (
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AWS_SESSION_TOKEN",
            "AWS_PROFILE",
            "AWS_CONFIG_FILE",
            "AWS_SHARED_CREDENTIALS_FILE",
        )
    }
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "must-not-win")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "must-not-win")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "must-not-win")
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "wrong-config"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "wrong-credentials"))

    session = create_s3_session(
        profile="default",
        config_file=config_path,
        credentials_file=credentials_path,
    )
    credentials = session.get_credentials()
    assert credentials is not None
    assert credentials.method == "custom-process"
    first = credentials.get_frozen_credentials()
    assert first.access_key == "test-key-1"
    assert s3_credentials_status(session)["provider"] == "custom-process"

    credentials._expiry_time = datetime.now(UTC) - timedelta(seconds=1)
    second = credentials.get_frozen_credentials()
    assert second.access_key == "test-key-2"
    assert counter.read_text(encoding="utf-8") == "2"
    assert os.environ["AWS_CONFIG_FILE"] == str(tmp_path / "wrong-config")
    assert os.environ["AWS_SHARED_CREDENTIALS_FILE"] == str(tmp_path / "wrong-credentials")
    assert env_before["AWS_PROFILE"] == os.environ.get("AWS_PROFILE")
