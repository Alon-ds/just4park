"""Synthetic tests for the host-only municipal browser bridge."""

import hashlib
import http.client
import io
import json
import threading
import time
import uuid

from scripts.appeals import appeal_bridge


def _post(
    port: int,
    path: str,
    body: dict,
    *,
    origin: str = appeal_bridge.ORIGIN,
    bearer: str = "test-jwt",
):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    connection.request(
        "POST",
        path,
        body=json.dumps(body),
        headers={
            "Origin": origin,
            "Content-Type": "application/json",
            "Authorization": f"Bearer {bearer}",
        },
    )
    response = connection.getresponse()
    result = response.status, json.loads(response.read())
    connection.close()
    return result


def test_bridge_health_has_no_appeal_data(monkeypatch):
    monkeypatch.delenv("APPEALS_BRIDGE_LIVE_ENABLED", raising=False)
    server = appeal_bridge.ThreadingHTTPServer(("127.0.0.1", 0), appeal_bridge.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=3)
        connection.request("GET", "/health")
        response = connection.getresponse()
        assert response.status == 200
        assert json.loads(response.read()) == {"status": "ok", "live_transfer_enabled": False}
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_bridge_rejects_wrong_origin_and_replay(monkeypatch):
    monkeypatch.setenv("APPEALS_BRIDGE_LIVE_ENABLED", "true")
    aid = str(uuid.uuid4())
    package = {
        "confirm": True,
        "text_hash": hashlib.sha256(b"test").hexdigest(),
        "is_demo": False,
        "never_submit": True,
        "start_url": "https://parking.tel-aviv.gov.il/ParkingReports?reportType=cancel",
        "fields": [{"key": "letter", "value": "test"}],
        "authority": "tel_aviv",
        "appeal_id": aid,
        "draft_id": "d",
        "target": "authority",
        "adapter": "parking",
        "category": "regular_parking_ticket",
    }
    monkeypatch.setattr(
        appeal_bridge, "urlopen", lambda *_args, **_kwargs: io.BytesIO(json.dumps(package).encode())
    )
    opened = threading.Event()
    monkeypatch.setattr(
        appeal_bridge.appeal_autofill, "run", lambda *_args, **_kwargs: opened.set()
    )
    server = appeal_bridge.ThreadingHTTPServer(("127.0.0.1", 0), appeal_bridge.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        status, _ = _post(port, "/challenge", {}, origin="https://evil.example")
        assert status == 403
        status, issued = _post(port, "/challenge", {})
        assert status == 200
        payload = {
            "nonce": issued["nonce"],
            "appeal_id": aid,
            "confirm": True,
            "text_hash": hashlib.sha256(b"test").hexdigest(),
        }
        assert _post(port, "/launch", {**payload, "confirm": False})[0] == 422
        assert _post(port, "/launch", payload, bearer="")[0] == 400
        assert _post(port, "/launch", {**payload, "url": "https://evil.example"})[0] == 400
        with appeal_bridge._lock:
            appeal_bridge._active.add(aid)
        assert _post(port, "/launch", payload)[1]["error"] == "already_open"
        with appeal_bridge._lock:
            appeal_bridge._active.discard(aid)
        payload["nonce"] = _post(port, "/challenge", {})[1]["nonce"]
        status, result = _post(port, "/launch", payload)
        assert status == 202
        assert result["status"] == "browser_opening"
        assert result["filled_keys"] == []
        assert result["unverified_keys"] == ["letter"]
        assert opened.wait(2)
        status, state = _post(port, "/status", {"appeal_id": payload["appeal_id"]})
        assert status == 200
        assert state["status"] in {"browser_opening", "browser_closed"}
        status, state = _post(
            port, "/status", {"appeal_id": payload["appeal_id"]}, bearer="wrong-jwt"
        )
        assert status == 404 and state["error"] == "not_found"
        status, _ = _post(port, "/launch", payload)
        assert status == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_bridge_rejects_unapproved_package(monkeypatch):
    monkeypatch.setenv("APPEALS_BRIDGE_LIVE_ENABLED", "true")
    package = {
        "text_hash": "b" * 64,
        "is_demo": False,
        "never_submit": True,
        "start_url": "https://parking.tel-aviv.gov.il/ParkingReports?reportType=cancel",
    }
    monkeypatch.setattr(
        appeal_bridge, "urlopen", lambda *_args, **_kwargs: io.BytesIO(json.dumps(package).encode())
    )
    server = appeal_bridge.ThreadingHTTPServer(("127.0.0.1", 0), appeal_bridge.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        _, issued = _post(port, "/challenge", {})
        status, _ = _post(
            port,
            "/launch",
            {
                "nonce": issued["nonce"],
                "appeal_id": str(uuid.uuid4()),
                "confirm": True,
                "text_hash": hashlib.sha256(b"test").hexdigest(),
            },
        )
        assert status == 502
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_bridge_rejects_expired_authorization(monkeypatch) -> None:
    monkeypatch.setenv("APPEALS_BRIDGE_LIVE_ENABLED", "true")
    server = appeal_bridge.ThreadingHTTPServer(("127.0.0.1", 0), appeal_bridge.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        _, issued = _post(port, "/challenge", {})
        with appeal_bridge._lock:
            appeal_bridge._nonces[issued["nonce"]] = time.monotonic() - 1
        status, _ = _post(
            port,
            "/launch",
            {
                "nonce": issued["nonce"],
                "appeal_id": str(uuid.uuid4()),
                "confirm": True,
                "text_hash": hashlib.sha256(b"test").hexdigest(),
            },
        )
        assert status == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_bridge_live_transfer_is_disabled_by_default(monkeypatch) -> None:
    monkeypatch.delenv("APPEALS_BRIDGE_LIVE_ENABLED", raising=False)
    server = appeal_bridge.ThreadingHTTPServer(("127.0.0.1", 0), appeal_bridge.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        _, issued = _post(port, "/challenge", {})
        status, result = _post(
            port,
            "/launch",
            {
                "nonce": issued["nonce"],
                "appeal_id": str(uuid.uuid4()),
                "confirm": True,
                "text_hash": hashlib.sha256(b"test").hexdigest(),
            },
        )
        assert status == 403
        assert result["error"] == "live_transfer_disabled"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
