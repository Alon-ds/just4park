import importlib.util
from pathlib import Path
from types import ModuleType

import httpx
import pytest

HANDLER_PATH = Path(__file__).parents[2] / "lambda" / "gis_poller" / "handler.py"
URL = "https://example.test/api/lots/v1/lots/ingest"


@pytest.fixture
def mod() -> ModuleType:
    # "lambda" is a Python keyword, so the package cannot be imported by name.
    spec = importlib.util.spec_from_file_location("gis_poller_handler", HANDLER_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INGEST_URL", URL)
    monkeypatch.setenv("INTERNAL_API_KEY", "s3cret")


def test_posts_with_internal_key_and_returns_result(
    mod: ModuleType, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"lots": 12, "snapshots": 12})

    monkeypatch.setattr(mod, "TRANSPORT", httpx.MockTransport(respond), raising=False)
    with caplog.at_level("INFO"):
        result = mod.handler({}, None)
    assert result == {"lots": 12, "snapshots": 12}
    assert seen[0].method == "POST" and str(seen[0].url) == URL
    assert seen[0].headers["x-internal-key"] == "s3cret"
    assert '"lots": 12' in caplog.text


def test_non_2xx_raises(mod: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        mod,
        "TRANSPORT",
        httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "no"})),
        raising=False,
    )
    with pytest.raises(httpx.HTTPStatusError):
        mod.handler({}, None)


def test_network_error_raises(mod: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    monkeypatch.setattr(mod, "TRANSPORT", httpx.MockTransport(boom), raising=False)
    with pytest.raises(httpx.ConnectTimeout):
        mod.handler({}, None)


@pytest.mark.parametrize("missing", ["INGEST_URL", "INTERNAL_API_KEY"])
def test_missing_env_raises_clear_error(
    mod: ModuleType, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.delenv(missing)
    with pytest.raises(RuntimeError, match=missing):
        mod.handler({}, None)
