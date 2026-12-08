"""Guard local Compose runtime protections without starting containers."""

import json
import os
import shutil
import subprocess

import pytest


@pytest.fixture(scope="module")
def compose_config() -> dict:
    if shutil.which("docker") is None:
        pytest.skip("Docker Compose is required to validate the local runtime config")

    env = {**os.environ, "JUST4PARK_ENV_FILE": ".env.example"}
    result = subprocess.run(
        ["docker", "compose", "config", "--format", "json"],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return json.loads(result.stdout)


def test_postgres_has_bounded_resources_and_patient_healthcheck(compose_config: dict) -> None:
    postgres = compose_config["services"]["postgres"]

    assert postgres["mem_limit"] == "805306368"
    assert postgres["cpus"] == 1.0
    assert postgres["shm_size"] == "268435456"
    assert postgres["restart"] == "unless-stopped"
    assert postgres["healthcheck"]["timeout"] == "10s"
    assert postgres["healthcheck"]["retries"] == 6
    assert postgres["healthcheck"]["start_period"] == "1m0s"


def test_compose_services_rotate_logs_and_restart_on_failure(compose_config: dict) -> None:
    services = compose_config["services"]

    for name, service in services.items():
        assert service["logging"] == {
            "driver": "json-file",
            "options": {"max-size": "10m", "max-file": "5"},
        }
        assert service["restart"] == ("no" if name == "rag-indexer" else "unless-stopped")
