"""Test deployment prerequisite failures without contacting a real host."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_deploy_inputs.sh"
SECRET_NAMES = ("EC2_HOST", "EC2_USER", "EC2_SSH_KEY", "EC2_KNOWN_HOSTS")


def _run(**overrides: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "GITHUB_REF": "refs/heads/main-1",
        "DEPLOY_SHA": "a" * 40,
        "EC2_HOST": "example.test",
        "EC2_USER": "ubuntu",
        "EC2_SSH_KEY": "test-private-key-not-real",
        "EC2_KNOWN_HOSTS": "test-host-key-not-real",
        **overrides,
    }
    return subprocess.run(
        ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=False
    )


def test_valid_deployment_inputs_pass() -> None:
    result = _run()
    assert result.returncode == 0
    assert "validated" in result.stdout
    assert "test-private-key-not-real" not in result.stdout + result.stderr


@pytest.mark.parametrize("name", SECRET_NAMES)
def test_missing_deployment_secret_fails_without_exposing_values(name: str) -> None:
    result = _run(**{name: ""})
    assert result.returncode != 0
    assert name in result.stderr
    assert "test-private-key-not-real" not in result.stdout + result.stderr
    assert "test-host-key-not-real" not in result.stdout + result.stderr


@pytest.mark.parametrize(
    "ref", ["refs/heads/main", "refs/heads/devloper", "refs/heads/feature", "refs/tags/v1", ""]
)
def test_non_release_branch_deployment_fails(ref: str) -> None:
    assert _run(GITHUB_REF=ref).returncode != 0


@pytest.mark.parametrize("sha", ["", "main", "a" * 39, "g" * 40, "A" * 40])
def test_invalid_deployment_sha_fails(sha: str) -> None:
    assert _run(DEPLOY_SHA=sha).returncode != 0
