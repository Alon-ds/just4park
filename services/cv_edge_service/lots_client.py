"""Posts gate crossings to the public-lots-service."""

import asyncio
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx

from services.cv_edge_service.gate import CrossingEvent

RETRIES = 3


class LotsServiceError(Exception):
    """An error from the lots service: a message and an optional error code."""

    def __init__(self, message: str, code: str | None = None) -> None:
        """Create the error with its message and code."""
        super().__init__(message)
        self.code = code


class LotsClient:
    """HTTP client for the lots service: checks that a user may operate a lot's gate, and sends
    crossing events. Uses the internal service key.
    """

    def __init__(
        self,
        base_url: str,
        internal_key: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        backoff_s: float = 0.5,
    ) -> None:
        """Create the client with the base URL, the internal key, an optional test transport and
        the retry back-off.
        """
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={"X-Internal-Key": internal_key},
            timeout=10.0,
            transport=transport,
        )
        self._backoff_s = backoff_s

    async def aclose(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()

    async def authorize_operator(self, lot_id: str, authorization: str) -> None:
        """Verify lot-level permission using the caller's JWT, not the CV service key."""
        url = f"/v1/lots/{quote(lot_id, safe='')}/gate/access"
        try:
            response = await self._client.get(url, headers={"Authorization": authorization})
        except httpx.HTTPError as exc:
            raise LotsServiceError(
                "Could not verify gate access", "LOTS_SERVICE_UNAVAILABLE"
            ) from exc
        if response.status_code == 204:
            return
        if response.status_code == 403:
            raise LotsServiceError("Not authorized for this lot", "FORBIDDEN")
        if response.status_code == 404:
            raise LotsServiceError("Parking lot not found", "NOT_FOUND")
        raise LotsServiceError("Could not verify gate access", "LOTS_SERVICE_UNAVAILABLE")

    async def post_event(
        self, lot_id: str, event: CrossingEvent, *, operator_id: str, at: datetime | None = None
    ) -> dict[str, Any]:
        """Send one crossing; network errors and 5xx are retried with the same event id,
        which the lots-service applies once."""
        body = {
            "event_id": str(event.event_id),
            "operator_id": operator_id,
            "type": event.type,
            "timestamp": (at or datetime.now(UTC)).isoformat(),
            "confidence": event.confidence,
        }
        url = f"/v1/lots/{quote(lot_id, safe='')}/events"
        last: Exception | None = None
        for attempt in range(RETRIES):
            try:
                resp = await self._client.post(url, json=body)
            except httpx.TransportError as exc:
                last = exc
            else:
                if resp.status_code < 500:
                    if resp.status_code >= 400:
                        err = _error(resp)
                        raise LotsServiceError(err.get("message", resp.text), err.get("code"))
                    data: dict[str, Any] = resp.json()
                    return data
                last = LotsServiceError(f"lots-service returned {resp.status_code}")
            await asyncio.sleep(self._backoff_s * 2**attempt)
        raise LotsServiceError(f"lots-service unreachable: {last}")


def _error(resp: httpx.Response) -> dict[str, Any]:
    """The error part of a lots-service error response, or an empty dict when the body is not valid
    JSON.
    """
    try:
        err = resp.json().get("error") or {}
        return err if isinstance(err, dict) else {}
    except ValueError:
        return {}
