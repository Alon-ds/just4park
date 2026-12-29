"""Local, visible Appeals browser launcher. Run on the owner's Mac, never in Docker.

The bridge accepts only the local Just4Park origin, obtains an approved package from
the authenticated Appeals API, and never accepts a URL, command, or package from a caller.
It does not submit municipal forms.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import uuid
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from scripts.appeals import appeal_autofill
from scripts.appeals.municipal_forms import adapter_for

ORIGIN = "http://127.0.0.1:5199"
APPEALS_API = "http://127.0.0.1:8005/v1/appeals"
HOST = "127.0.0.1"
PORT = 8765
NONCE_LIFETIME = 30
_nonces: dict[str, float] = {}
_active: set[str] = set()


@dataclass
class ProgressState:
    """The progress of one launched appeal: a digest of the token, when it expires, the status, and
    the fields that were filled and those that were not.
    """

    token_digest: str
    expires_at: float
    status: str
    filled_keys: list[str]
    unverified_keys: list[str]


_progress: dict[str, ProgressState] = {}
_lock = threading.Lock()
PROGRESS_LIFETIME = 900


class Handler(BaseHTTPRequestHandler):
    """The local HTTP server of the bridge. It accepts requests only from the local Just4Park
    address and never logs URLs, tokens or personal data.
    """

    def log_message(self, _format: str, *_args: object) -> None:
        """Do nothing: requests are never logged, because they can hold private data."""
        # Never log URLs, tokens, private appeal text, or applicant details.
        pass

    def _reply(self, status: int, body: dict[str, object]) -> None:
        """Send a JSON answer with the allowed origin and no caching."""
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", ORIGIN)
        self.send_header("Vary", "Origin")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _trusted(self) -> bool:
        """True when the request comes from the Just4Park site's origin and from this computer."""
        return self.headers.get("Origin") == ORIGIN and self.client_address[0] == HOST

    def do_GET(self) -> None:  # noqa: N802
        """Answer only the local health check, with whether live transfer is enabled."""
        if self.path != "/health" or self.client_address[0] != HOST:
            self._reply(404, {"error": "not_found"})
            return
        self._reply(
            200,
            {
                "status": "ok",
                "live_transfer_enabled": os.environ.get("APPEALS_BRIDGE_LIVE_ENABLED") == "true",
            },
        )

    def do_OPTIONS(self) -> None:  # noqa: N802
        """Answer the browser's permission check for the three POST paths, only for a trusted
        request.
        """
        if not self._trusted() or self.path not in {"/challenge", "/launch", "/status"}:
            self.send_error(403)
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", ORIGIN)
        self.send_header("Access-Control-Allow-Methods", "POST")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Max-Age", "0")
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        """Handle the three requests of the site: /challenge gives a one-time nonce; /launch checks
        the nonce, the user's consent and the authenticated token, gets the approved package
        from the Appeals API, checks that it is valid and then opens the visible browser;
        /status returns the progress for the user's token. The bridge never accepts a URL or a
        package from the caller.
        """
        if not self._trusted():
            self._reply(403, {"error": "origin_rejected"})
            return
        if self.path == "/challenge":
            with _lock:
                now = time.monotonic()
                for key, expiry in list(_nonces.items()):
                    if expiry <= now:
                        del _nonces[key]
                for key, entry in list(_progress.items()):
                    if entry.expires_at <= now:
                        del _progress[key]
                nonce = secrets.token_urlsafe(32)
                _nonces[nonce] = now + NONCE_LIFETIME
            self._reply(200, {"nonce": nonce, "expires_in": NONCE_LIFETIME})
            return
        if self.path == "/status":
            length = self.headers.get("Content-Length", "")
            if not length.isdecimal() or not 0 < int(length) <= 512:
                self._reply(400, {"error": "invalid_request"})
                return
            try:
                body = json.loads(self.rfile.read(int(length)))
                appeal_id = str(uuid.UUID(body["appeal_id"]))
                bearer = self.headers.get("Authorization", "")
                if not bearer.startswith("Bearer ") or not bearer[7:].strip() or len(bearer) > 4096:
                    raise ValueError
            except (ValueError, KeyError, TypeError, json.JSONDecodeError):
                self._reply(400, {"error": "invalid_request"})
                return
            digest = hashlib.sha256(bearer.encode()).hexdigest()
            with _lock:
                state = _progress.get(appeal_id)
                if state and state.expires_at <= time.monotonic():
                    del _progress[appeal_id]
                    state = None
                if state is None or not hmac.compare_digest(state.token_digest, digest):
                    self._reply(404, {"error": "not_found"})
                    return
                visible: dict[str, object] = {
                    "status": state.status,
                    "filled_keys": state.filled_keys,
                    "unverified_keys": state.unverified_keys,
                }
            self._reply(200, visible)
            return
        if self.path != "/launch":
            self._reply(404, {"error": "not_found"})
            return
        if os.environ.get("APPEALS_BRIDGE_LIVE_ENABLED") != "true":
            self._reply(403, {"error": "live_transfer_disabled"})
            return
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or not 0 < int(length) <= 2048:
            self._reply(400, {"error": "invalid_request"})
            return
        try:
            body = json.loads(self.rfile.read(int(length)))
            appeal_id = str(uuid.UUID(body["appeal_id"]))
            text_hash = body["text_hash"]
            nonce = body["nonce"]
            target = body.get("target", "authority")
            if set(body) - {
                "target",
                "appeal_id",
                "nonce",
                "text_hash",
                "confirm",
                "notice_type",
                "personal_confirmed",
            }:
                raise ValueError
            if body.get("confirm") is not True:
                self._reply(422, {"error": "consent_required"})
                return
            notice = body.get("notice_type")
            if target == "municipal" and notice not in ("fine_notice", "fine_decision"):
                self._reply(422, {"error": "notice_required"})
                return
            bearer = self.headers.get("Authorization", "")
            if not isinstance(text_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", text_hash):
                raise ValueError
            if (
                not isinstance(nonce, str)
                or not bearer.startswith("Bearer ")
                or not bearer[7:].strip()
                or len(bearer) > 4096
            ):
                raise ValueError
            if target not in {"authority", "municipal"}:
                raise ValueError
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            self._reply(400, {"error": "invalid_request"})
            return
        with _lock:
            expiry = _nonces.pop(nonce, 0.0)
            if expiry <= time.monotonic():
                self._reply(409, {"error": "authorization_expired_or_replayed"})
                return
            if appeal_id in _active:
                self._reply(409, {"error": "already_open"})
                return
            _active.add(appeal_id)
        try:
            payload = json.dumps(
                {
                    "text_hash": text_hash,
                    "target": target,
                    "confirm": True,
                    "notice_type": notice,
                    "personal_confirmed": body.get("personal_confirmed") is True,
                }
            ).encode()
            request = Request(
                f"{APPEALS_API}/{appeal_id}/autofill",
                data=payload,
                method="POST",
                headers={"Authorization": bearer, "Content-Type": "application/json"},
            )
            with urlopen(request, timeout=12) as response:  # noqa: S310 - fixed loopback URL
                package = json.load(response)
            if (
                package.get("text_hash") != text_hash
                or package.get("is_demo") is not False
                or not package.get("never_submit")
            ):
                raise ValueError("invalid approved package")
            adapter_for(package)
            if body.get("personal_confirmed") is not True and any(
                f["key"] in {"id_number", "full_name", "phone", "email", "address"}
                for f in package["fields"]
            ):
                raise ValueError("personal confirmation missing")
            (letter,) = [f["value"] for f in package["fields"] if f["key"] == "letter"]
            if (
                package["appeal_id"] != appeal_id
                or not package["draft_id"]
                or hashlib.sha256(letter.encode()).hexdigest() != text_hash
            ):
                raise ValueError("invalid draft")
            if package.get("target") != target or package.get("notice_type") != notice:
                raise ValueError("incorrect municipal adapter")
            if not appeal_autofill.allowed_url(str(package.get("start_url", "")), demo=False):
                raise ValueError("unapproved municipal origin")
        except (
            HTTPError,
            URLError,
            ValueError,
            TimeoutError,
            KeyError,
            TypeError,
            AttributeError,
        ) as exc:
            with _lock:
                _active.discard(appeal_id)
            reason = {401: "invalid_auth", 403: "invalid_auth", 409: "stale_draft"}.get(
                getattr(exc, "code", 0)
            )
            self._reply(502, {"error": reason or "approved_package_unavailable"})
            return

        with _lock:
            _progress[appeal_id] = ProgressState(
                token_digest=hashlib.sha256(bearer.encode()).hexdigest(),
                expires_at=time.monotonic() + PROGRESS_LIFETIME,
                status="browser_opening",
                filled_keys=[],
                unverified_keys=[field["key"] for field in package.get("fields", [])],
            )

        def update(status: str, filled_keys: list[str] | None = None) -> None:
            """Record the status and the filled fields of the launched appeal, and the fields that
            are still not filled.
            """
            with _lock:
                state = _progress.get(appeal_id)
                if state is not None:
                    state.status = status
                    if filled_keys is not None:
                        state.filled_keys = sorted(set(filled_keys))
                        state.unverified_keys = [
                            field["key"]
                            for field in package.get("fields", [])
                            if field["key"] not in state.filled_keys
                        ]
                    state.expires_at = time.monotonic() + PROGRESS_LIFETIME

        def launch() -> None:
            """Run the browser autofill in a background thread and keep its status up to date; at
            the end the status is "browser_closed" or "failed".
            """
            try:
                appeal_autofill.run(package, headless=False, progress=update)
            except Exception:  # noqa: BLE001 - never log personal package data
                update("failed")
            finally:
                with _lock:
                    state = _progress.get(appeal_id)
                    if state is not None and state.status != "failed":
                        state.status = "browser_closed"
                with _lock:
                    _active.discard(appeal_id)

        threading.Thread(target=launch, name="appeal-visible-browser", daemon=True).start()
        # 202 confirms only that a launch was queued. The municipal form is still
        # behind identification, so no field may be reported as filled here.
        self._reply(
            202,
            {
                "status": "browser_opening",
                "filled_keys": [],
                "unverified_keys": [field["key"] for field in package.get("fields", [])],
                "verified_fields": bool(package.get("verified_fields")),
            },
        )


def main() -> None:
    """Start the local bridge server and run until stopped."""
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Appeals local browser bridge listening on {HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
