import inspect
import re
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
from langchain_core.tools import StructuredTool
from pydantic import ValidationError, create_model

from services.ai_service.agent.context import AgentContext
from services.ai_service.agent.places import TEL_AVIV_PLACES
from services.ai_service.rag.retriever import retrieve
from services.shared.config import settings
from services.shared.models import LotStatus
from services.shared.schemas.search_v2 import (
    AvailabilityEvidenceSchema,
    CoordV2,
    ParkingKind,
    PriceStatus,
    RecommendedLotSchema,
    SearchRequestV2,
    SearchResponseV2,
)

__all__ = ["TEL_AVIV_PLACES", "build_tools", "ToolOutput"]

ISRAEL_TZ = ZoneInfo("Asia/Jerusalem")
HTTP_TIMEOUT_S = 10.0
MAX_RADIUS_M = 5000
ERROR_PREFIX = "\u05e9\u05d2\u05d9\u05d0\u05d4"

# (text for the LLM, artifact: {"sources": [...], "pending_action": {...}})
ToolOutput = tuple[str, dict[str, Any]]

STATUS_HE: dict[LotStatus, str] = {
    LotStatus.AVAILABLE: "\u05e4\u05e0\u05d5\u05d9",
    LotStatus.LIMITED: "\u05de\u05e7\u05d5\u05de\u05d5\u05ea \u05de\u05d5\u05d2\u05d1\u05dc\u05d9\u05dd",
    LotStatus.FULL: "\u05de\u05dc\u05d0",
    LotStatus.CLOSED: "\u05e1\u05d2\u05d5\u05e8",
    LotStatus.UNKNOWN: "\u05d0\u05d9\u05df \u05e0\u05ea\u05d5\u05df \u05d6\u05de\u05d9\u05e0\u05d5\u05ea",
}
DAYS_HE = [
    "\u05e8\u05d0\u05e9\u05d5\u05df",
    "\u05e9\u05e0\u05d9",
    "\u05e9\u05dc\u05d9\u05e9\u05d9",
    "\u05e8\u05d1\u05d9\u05e2\u05d9",
    "\u05d7\u05de\u05d9\u05e9\u05d9",
    "\u05e9\u05d9\u05e9\u05d9",
    "\u05e9\u05d1\u05ea",
]
PACKAGE_HE = {
    "hourly": "\u05e9\u05e2\u05ea\u05d9\u05ea",
    "daily": "\u05d9\u05d5\u05de\u05d9\u05ea",
    "nightly": "\u05dc\u05d9\u05dc\u05d9\u05ea",
}


class ToolError(Exception):
    """A failure the LLM should hear about as a short Hebrew message."""


def _error(message: str) -> ToolOutput:
    """A tool result that reports an error to the model: the error text and no data."""
    return f"{ERROR_PREFIX}: {message}", {}


def _parse_dt(value: str) -> datetime:
    """Parse an ISO date-time; a time without a time zone is taken as Israel time. Raises a
    ToolError for an invalid value.
    """
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ToolError(
            f"\u05e4\u05d5\u05e8\u05de\u05d8 \u05d6\u05de\u05df \u05dc\u05d0 \u05ea\u05e7\u05d9\u05df '{value}', \u05e0\u05d3\u05e8\u05e9 ISO 8601"
        ) from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=ISRAEL_TZ)


def _time_range(start_at: str, end_at: str) -> tuple[datetime, datetime]:
    """Parse a start and an end time and check that the end is after the start."""
    start, end = _parse_dt(start_at), _parse_dt(end_at)
    if end.astimezone(UTC) <= start.astimezone(UTC):
        raise ToolError(
            "\u05d6\u05de\u05df \u05d4\u05e1\u05d9\u05d5\u05dd \u05d7\u05d9\u05d9\u05d1 \u05dc\u05d4\u05d9\u05d5\u05ea \u05d0\u05d7\u05e8\u05d9 \u05d6\u05de\u05df \u05d4\u05d4\u05ea\u05d7\u05dc\u05d4"
        )
    return start, end


_LOT_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _safe_lot_id(value: str) -> str:
    """Check a lot id written by the model before it is put into a URL.

    Only ids that match the allowed pattern pass (otherwise a ToolError in Hebrew says the lot id is
    invalid). The id is then percent-encoded, so it cannot change the URL path.
    """
    if not _LOT_ID.fullmatch(value):
        raise ToolError(
            "\u05de\u05d6\u05d4\u05d4 \u05d4\u05d7\u05e0\u05d9\u05d5\u05df \u05dc\u05d0 \u05ea\u05e7\u05d9\u05df"
        )
    return quote(value, safe="")


def _parse_uuid(value: str, what: str) -> str:
    """Check that the text is a valid UUID and return it as a string; raises a ToolError naming
    what is invalid.
    """
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise ToolError(f"{what} \u05dc\u05d0 \u05ea\u05e7\u05d9\u05df") from exc


class _Downstream:
    """httpx wrapper: forwards the caller's Authorization and maps failures to ToolError."""

    def __init__(self, ctx: AgentContext) -> None:
        """Keep the agent context (the user's token and the HTTP transport)."""
        self._ctx = ctx

    async def request(
        self, service: str, base_url: str, method: str, path: str, **kwargs: Any
    ) -> Any:
        """Call another service with the user's own authorization and a timeout, and return its
        JSON. Failures become a ToolError with a readable message.
        """
        async with httpx.AsyncClient(
            base_url=base_url,
            timeout=HTTP_TIMEOUT_S,
            transport=self._ctx.transport,
            headers={"Authorization": self._ctx.authorization},
        ) as client:
            try:
                resp = await client.request(method, path, **kwargs)
            except httpx.HTTPError as exc:
                raise ToolError(
                    f"\u05d4\u05e9\u05d9\u05e8\u05d5\u05ea {service} \u05d0\u05d9\u05e0\u05d5 \u05d6\u05de\u05d9\u05df \u05db\u05e8\u05d2\u05e2"
                ) from exc
        if resp.status_code >= 400:
            raise ToolError(self._describe(service, resp))
        return resp.json()

    @staticmethod
    def _describe(service: str, resp: httpx.Response) -> str:
        """A readable message for a failed response (not found, no permission, service down, or the
        error message of the service).
        """
        if resp.status_code == 404:
            return f"{service}: \u05d4\u05e4\u05e8\u05d9\u05d8 \u05d4\u05de\u05d1\u05d5\u05e7\u05e9 \u05dc\u05d0 \u05e0\u05de\u05e6\u05d0"
        if resp.status_code in (401, 403):
            return f"{service}: \u05d0\u05d9\u05df \u05d4\u05e8\u05e9\u05d0\u05d4 \u05dc\u05d1\u05e6\u05e2 \u05d0\u05ea \u05d4\u05e4\u05e2\u05d5\u05dc\u05d4"
        if resp.status_code >= 500:
            return f"\u05d4\u05e9\u05d9\u05e8\u05d5\u05ea {service} \u05d0\u05d9\u05e0\u05d5 \u05d6\u05de\u05d9\u05df \u05db\u05e8\u05d2\u05e2"
        try:
            detail = resp.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            detail = f"HTTP {resp.status_code}"
        return (
            f"{service}: \u05d4\u05d1\u05e7\u05e9\u05d4 \u05e0\u05d3\u05d7\u05ea\u05d4 ({detail})"
        )


def _freshness_note(availability: AvailabilityEvidenceSchema) -> str:
    """A short note on how old the availability reading is, or that there is no data."""
    if availability.source == "none":
        return "\u05d0\u05d9\u05df \u05e0\u05ea\u05d5\u05df \u05d6\u05de\u05d9\u05e0\u05d5\u05ea"
    minutes = availability.freshness_minutes
    age = (
        f" (\u05dc\u05e4\u05e0\u05d9 {round(minutes)} \u05d3\u05e7\u05d5\u05ea)"
        if minutes is not None
        else ""
    )
    if availability.is_stale:
        return ""  # staleness is stated inline with the status
    if availability.source == "forecast":
        return "\u05ea\u05d7\u05d6\u05d9\u05ea \u05d4\u05d9\u05e1\u05d8\u05d5\u05e8\u05d9\u05ea, \u05dc\u05d0 \u05e0\u05ea\u05d5\u05df \u05d7\u05d9"
    if availability.source == "sample":
        return "\u05e0\u05ea\u05d5\u05e0\u05d9 \u05d3\u05d5\u05d2\u05de\u05d4 (\u05d3\u05de\u05d5), \u05dc\u05d0 \u05e0\u05ea\u05d5\u05df \u05d0\u05de\u05d9\u05ea\u05d9"
    return f"\u05e0\u05ea\u05d5\u05df \u05e2\u05d3\u05db\u05e0\u05d9{age}"


def _lot_line(rank: int, lot: RecommendedLotSchema) -> str:
    """One line describing a public lot for the model: rank, name, status and its age, price,
    walking and driving time.
    """
    availability = lot.availability
    status = LotStatus(availability.tier.value)
    if availability.source == "none":
        status = LotStatus.UNKNOWN
    status_text = STATUS_HE[status]
    if availability.is_stale and status is not LotStatus.UNKNOWN:
        minutes = availability.freshness_minutes
        age = (
            f"\u05dc\u05e4\u05e0\u05d9 {round(minutes)} \u05d3\u05e7\u05d5\u05ea, "
            if minutes is not None
            else ""
        )
        status_text += (
            f" ({age}\u05e0\u05ea\u05d5\u05df \u05dc\u05d0 \u05e2\u05d3\u05db\u05e0\u05d9)"
        )
    total = lot.price.total_agorot
    price = (
        f"₪{Decimal(total) / 100:.2f}"
        if lot.price.status == PriceStatus.exact and total is not None
        else "\u05de\u05d7\u05d9\u05e8 \u05dc\u05d0 \u05d9\u05d3\u05d5\u05e2"
    )
    note = _freshness_note(availability)
    kind = "חניון הדמיה, לא חניון אמיתי" if lot.is_demo else "חניון ציבורי"
    return (
        f"{rank}. [{kind}] {lot.name} (id={lot.lot_id}) | \u05de\u05e8\u05d7\u05e7 {lot.distance_m:.0f} \u05de' | "
        f"\u05e1\u05d8\u05d8\u05d5\u05e1: {status_text} | {note + ' | ' if note else ''}\u05ea\u05e2\u05e8\u05d9\u05e3: {price} | "
        f"\u05e6\u05d9\u05d5\u05df {lot.ranking.score:.2f}"
    )


def _listing_line(rank: int, item: dict[str, Any]) -> str:
    """One line describing a private listing for the model: rank, id, distance, availability, total
    price and access.
    """
    package = PACKAGE_HE.get(item["package_type"], item["package_type"])
    return (
        f"{rank}. [\u05d7\u05e0\u05d9\u05d4 \u05e4\u05e8\u05d8\u05d9\u05ea] (listing_id={item['id']}) | \u05de\u05e8\u05d7\u05e7 {item['distance_m']:.0f} \u05de' | "
        f"\u05e1\u05d8\u05d8\u05d5\u05e1: \u05d6\u05de\u05d9\u05e0\u05d4 \u05d1\u05d7\u05dc\u05d5\u05df \u05d4\u05d6\u05de\u05df \u05d4\u05de\u05d1\u05d5\u05e7\u05e9 (\u05dc\u05e4\u05d9 \u05d4\u05d6\u05de\u05d9\u05e0\u05d5\u05ea \u05e9\u05d4\u05d1\u05e2\u05dc\u05d9\u05dd \u05e4\u05e8\u05e1\u05dd) | \u05d7\u05d1\u05d9\u05dc\u05d4 {package} | "
        f"\u05de\u05d7\u05d9\u05e8 \u05db\u05d5\u05dc\u05dc ₪{item['total']} | \u05d2\u05d9\u05e9\u05d4: {item['access_type']}"
    )


def build_tools(ctx: AgentContext) -> dict[str, StructuredTool]:
    """Create the assistant's tools: search parking (public lots and private listings), get the
    tariff rules of a lot, get the user's routine, get a price quote for a private listing, and
    prepare a hold. Every tool is wrapped so that errors reach the model as text.
    """
    api = _Downstream(ctx)
    lots_url, market_url = settings.PUBLIC_LOTS_SERVICE_URL, settings.MARKETPLACE_SERVICE_URL

    async def search_parking(
        destination_lat: float,
        destination_lon: float,
        start_at: str,
        end_at: str,
        radius_m: int = 800,
        max_price: float | None = None,
        include_unknown_price_alternatives: bool = False,
    ) -> ToolOutput:
        """Search public lots (search v2, without routing) and private listings near a destination
        for a time range, with an optional budget. If both sources fail it reports an error, and
        if only one fails it shows the other with a note.
        """
        start, end = _time_range(start_at, end_at)
        radius_m = max(50, min(radius_m, MAX_RADIUS_M))
        budget = Decimal(str(max_price)) if max_price is not None else None
        if budget is not None and (not budget.is_finite() or budget < 0):
            return _error("The parking budget must be a non-negative amount in ILS.")
        try:
            lot_request = SearchRequestV2(
                destination=CoordV2(lat=destination_lat, lon=destination_lon),
                radius_m=radius_m,
                arrival_at=start,
                exit_at=end,
                max_total_agorot=int(budget * 100) if budget is not None else None,
                include_unknown_price_alternatives=(
                    budget is not None and include_unknown_price_alternatives
                ),
                parking_kind=ParkingKind.public,
                routing_enabled=False,
            )
        except ValidationError:
            return _error("The parking search destination or time window is invalid.")
        listing_params: dict[str, Any] = {
            "lat": destination_lat,
            "lon": destination_lon,
            "radius_m": radius_m,
            "start_at": start.isoformat(),
            "end_at": end.isoformat(),
        }
        if budget is not None:
            listing_params["max_price"] = str(budget)

        failures: list[str] = []
        lots: list[RecommendedLotSchema] = []
        alternatives: list[RecommendedLotSchema] = []
        listings: list[dict[str, Any]] = []
        try:
            data = await api.request(
                "\u05d4\u05d7\u05e0\u05d9\u05d5\u05e0\u05d9\u05dd \u05d4\u05e6\u05d9\u05d1\u05d5\u05e8\u05d9\u05d9\u05dd",
                lots_url,
                "POST",
                "/v1/lots/search/v2",
                json=lot_request.model_dump(mode="json", exclude_none=True),
            )
            public_search = SearchResponseV2.model_validate(data)
            lots = public_search.recommendations
            if lot_request.include_unknown_price_alternatives:
                alternatives = public_search.unknown_price_alternatives
        except ToolError as exc:
            failures.append(
                f"\u05d7\u05e0\u05d9\u05d5\u05e0\u05d9\u05dd \u05e6\u05d9\u05d1\u05d5\u05e8\u05d9\u05d9\u05dd: {exc} (\u05dc\u05d0 \u05d6\u05de\u05d9\u05df, \u05d0\u05d9\u05df \u05e0\u05ea\u05d5\u05e0\u05d9\u05dd \u05e2\u05dc\u05d9\u05d4\u05dd)"
            )
        except ValueError:
            failures.append("The public parking service returned an invalid search result.")
        try:
            listings = await api.request(
                "\u05e9\u05d5\u05e7 \u05d4\u05d7\u05e0\u05d9\u05d5\u05ea \u05d4\u05e4\u05e8\u05d8\u05d9\u05d5\u05ea",
                market_url,
                "GET",
                "/v1/listings/search",
                params=listing_params,
            )
        except ToolError as exc:
            failures.append(
                f"\u05d7\u05e0\u05d9\u05d5\u05ea \u05e4\u05e8\u05d8\u05d9\u05d5\u05ea: {exc} (\u05dc\u05d0 \u05d6\u05de\u05d9\u05df, \u05d0\u05d9\u05df \u05e0\u05ea\u05d5\u05e0\u05d9\u05dd \u05e2\u05dc\u05d9\u05d4\u05df)"
            )
        if len(failures) == 2:
            return _error(
                "\u05e9\u05e0\u05d9 \u05de\u05e7\u05d5\u05e8\u05d5\u05ea \u05d4\u05d7\u05d9\u05e4\u05d5\u05e9 \u05d0\u05d9\u05e0\u05dd \u05d6\u05de\u05d9\u05e0\u05d9\u05dd \u05db\u05e8\u05d2\u05e2. "
                + " ".join(failures)
            )

        lines = [_lot_line(index, lot) for index, lot in enumerate(lots, start=1)]
        lines.extend(
            _listing_line(index, item) for index, item in enumerate(listings, start=len(lots) + 1)
        )
        sources = [f"lot:{lot.lot_id}" for lot in lots]
        sources.extend(f"listing:{item['id']}" for item in listings)
        header = f"\u05ea\u05d5\u05e6\u05d0\u05d5\u05ea \u05d7\u05d9\u05e4\u05d5\u05e9 ({len(lines)} \u05d0\u05e4\u05e9\u05e8\u05d5\u05d9\u05d5\u05ea):"
        if not lines:
            header = "\u05dc\u05d0 \u05e0\u05de\u05e6\u05d0\u05d5 \u05d0\u05e4\u05e9\u05e8\u05d5\u05d9\u05d5\u05ea \u05d7\u05e0\u05d9\u05d4 \u05d1\u05d8\u05d5\u05d5\u05d7 \u05d4\u05e0\u05ea\u05d5\u05df."
        footer = (["\u05d4\u05e2\u05e8\u05d4: " + " ".join(failures)] if failures else []) + [
            "\u05d6\u05de\u05d9\u05e0\u05d5\u05ea \u05de\u05d5\u05e6\u05d2\u05ea \u05e8\u05e7 \u05db\u05e4\u05d9 \u05e9\u05de\u05d5\u05e4\u05d9\u05e2\u05d4 \u05dc\u05e2\u05d9\u05dc; \u05d0\u05d9\u05df \u05dc\u05e9\u05e2\u05e8 \u05d6\u05de\u05d9\u05e0\u05d5\u05ea \u05e2\u05d1\u05d5\u05e8 '\u05d0\u05d9\u05df \u05e0\u05ea\u05d5\u05df \u05d6\u05de\u05d9\u05e0\u05d5\u05ea'."
        ]
        if alternatives:
            lines.append("Parking alternatives with prices unavailable for budget verification:")
            lines.extend(_lot_line(index, lot) for index, lot in enumerate(alternatives, start=1))
            sources.extend(f"lot:{lot.lot_id}" for lot in alternatives)
        return "\n".join([header, *lines, *footer]), {"sources": sources}

    async def get_tariff_rules(lot_id: str) -> ToolOutput:
        """Get the published tariffs (day, night, daily) and notes of a public lot."""
        parts: list[str] = []
        sources: list[str] = []
        lot = await api.request(
            "\u05d4\u05d7\u05e0\u05d9\u05d5\u05e0\u05d9\u05dd \u05d4\u05e6\u05d9\u05d1\u05d5\u05e8\u05d9\u05d9\u05dd",
            lots_url,
            "GET",
            f"/v1/lots/{_safe_lot_id(lot_id)}",
        )
        fields = (
            ("day tariff", lot.get("tariff_day_text"), lot.get("tariff_day")),
            ("night tariff", lot.get("tariff_night_text"), lot.get("tariff_night")),
            ("daily tariff", lot.get("tariff_daily_text"), lot.get("tariff_daily")),
        )
        tariffs = [
            f"{label}: {raw if raw else (f'₪{numeric:g}' if numeric is not None else 'no data')}"
            for label, raw, numeric in fields
        ]
        parts.append(
            f"Live public-lots API record for {lot['name']} (id={lot['id']}): "
            + "; ".join(tariffs)
            + f"; opening hours: {lot.get('opening_hours') or 'no data'}; "
            + f"tariff notes: {lot.get('tariff_notes') or 'no data'}."
        )
        sources.append(f"lot:{lot['id']}")
        return "\n".join(parts), {"sources": sources}

    async def search_legal_guidance(question: str) -> ToolOutput:
        """Retrieve sourced parking-property guidance without making a legal determination."""
        try:
            result = (
                await ctx.retriever(question, source_prefix="legal/", require_citations=True)
                if ctx.retriever is not None
                else await retrieve(question, source_prefix="legal/", require_citations=True)
            )
        except Exception:
            return _error("The legal document index is unavailable right now")
        legal_chunks = [
            chunk
            for chunk in result.chunks
            if chunk.source.startswith("legal/") and chunk.citations
        ]
        if not legal_chunks:
            return (
                "No supporting source was found in the legal document index. "
                "Do not infer that the rental is permitted. Obtain a current land registry "
                "extract, condominium order, plan and bylaws, plus any relevant agreement.",
                {"sources": []},
            )
        sources = list(dict.fromkeys(chunk.source for chunk in legal_chunks))
        evidence = "\n".join(
            f"Source {chunk.source}: {chunk.text}\nOfficial sources for this evidence: "
            + ", ".join(chunk.citations)
            for chunk in legal_chunks
        )
        citations = list(dict.fromkeys(url for chunk in legal_chunks for url in chunk.citations))
        limitations = (
            "This is sourced general information, not a legal determination for a specific "
            "building. An address alone is insufficient. Verify the current land registry "
            "extract, condominium order, plan and bylaws, ownership or attachment of the "
            "parking space, private agreements, and planning or permit restrictions."
        )
        return f"{evidence}\n{limitations}", {"sources": [*sources, *citations]}

    async def get_routine() -> ToolOutput:
        """Get the user's saved routines (parking trips)."""
        routines = await api.request(
            "\u05e9\u05d9\u05e8\u05d5\u05ea \u05d4\u05de\u05e9\u05ea\u05de\u05e9\u05d9\u05dd",
            settings.USER_SERVICE_URL,
            "GET",
            "/v1/routines",
        )
        if not routines:
            return (
                "\u05d0\u05d9\u05df \u05e9\u05d2\u05e8\u05d4 \u05e9\u05de\u05d5\u05e8\u05d4 \u05dc\u05de\u05e9\u05ea\u05de\u05e9.",
                {"sources": ["user-routines"]},
            )
        lines = [
            f"- {r['label'] or '\u05dc\u05dc\u05d0 \u05e9\u05dd'}: \u05d9\u05d5\u05dd {DAYS_HE[r['day_of_week']]} \u05d1-{r['departure_time']}, "
            f"\u05d9\u05e2\u05d3 {r['destination_lat']}, {r['destination_lon']}"
            for r in routines
        ]
        return (
            "\u05d4\u05e9\u05d2\u05e8\u05d4 \u05d4\u05e9\u05de\u05d5\u05e8\u05d4 \u05e9\u05dc \u05d4\u05de\u05e9\u05ea\u05de\u05e9:\n"
            + "\n".join(lines),
            {"sources": ["user-routines"]},
        )

    async def get_quote(listing_id: str, start_at: str, end_at: str) -> ToolOutput:
        """Ask the marketplace for a price quote for a private listing and a time range. The quote
        is a proposal, not a booking.
        """
        listing = _parse_uuid(listing_id, "\u05de\u05d6\u05d4\u05d4 \u05d4\u05d7\u05e0\u05d9\u05d4")
        start, end = _time_range(start_at, end_at)
        quote = await api.request(
            "\u05e9\u05d5\u05e7 \u05d4\u05d7\u05e0\u05d9\u05d5\u05ea \u05d4\u05e4\u05e8\u05d8\u05d9\u05d5\u05ea",
            market_url,
            "POST",
            "/v1/quotes",
            json={"listing_id": listing, "start_at": start.isoformat(), "end_at": end.isoformat()},
        )
        text = (
            f"\u05d4\u05e6\u05e2\u05ea \u05de\u05d7\u05d9\u05e8 (quote_id={quote['id']}): \u05d7\u05e0\u05d9\u05d4 {quote['listing_id']}, "
            f'{quote["start_at"]} \u05e2\u05d3 {quote["end_at"]}, \u05e1\u05d4"\u05db ₪{quote["total"]}. '
            f"\u05ea\u05e7\u05e4\u05d4 \u05e2\u05d3 {quote['expires_at']}. \u05d4\u05d4\u05e6\u05e2\u05d4 \u05d0\u05d9\u05e0\u05d4 \u05d4\u05d6\u05de\u05e0\u05d4; \u05e0\u05d3\u05e8\u05e9 \u05d0\u05d9\u05e9\u05d5\u05e8 \u05de\u05e4\u05d5\u05e8\u05e9 \u05e9\u05dc \u05d4\u05de\u05e9\u05ea\u05de\u05e9."
        )
        return text, {"sources": [f"listing:{listing}"]}

    async def create_hold(quote_id: str) -> ToolOutput:
        """Prepare a booking from a quote. It does not book: it only returns an action that the app
        shows to the user, who must confirm. The assistant never books by itself.
        """
        quote = _parse_uuid(
            quote_id,
            "\u05de\u05d6\u05d4\u05d4 \u05d4\u05e6\u05e2\u05ea \u05d4\u05de\u05d7\u05d9\u05e8",
        )
        # Autonomous booking is a non-goal: no POST /v1/bookings here. The UI asks the user
        # to confirm and then calls the marketplace directly.
        return (
            "\u05d4\u05d4\u05d6\u05de\u05e0\u05d4 \u05d4\u05d5\u05db\u05e0\u05d4 \u05d5\u05de\u05de\u05ea\u05d9\u05e0\u05d4 \u05dc\u05d0\u05d9\u05e9\u05d5\u05e8 \u05de\u05e4\u05d5\u05e8\u05e9 \u05e9\u05dc \u05d4\u05de\u05e9\u05ea\u05de\u05e9 \u05d1\u05de\u05de\u05e9\u05e7. \u05e2\u05d3\u05d9\u05d9\u05df \u05dc\u05d0 \u05d1\u05d5\u05e6\u05e2\u05d4 \u05d4\u05d6\u05de\u05e0\u05d4. "
            "\u05d1\u05e7\u05e9 \u05de\u05d4\u05de\u05e9\u05ea\u05de\u05e9 \u05dc\u05d0\u05e9\u05e8.",
            {"pending_action": {"type": "confirm_booking", "quote_id": quote}},
        )

    def wrap(fn: Callable[..., Awaitable[ToolOutput]]) -> Callable[..., Awaitable[ToolOutput]]:
        """Wrap a tool so that a ToolError or any other error becomes an error text for the model
        instead of an exception.
        """

        async def safe(**kwargs: Any) -> ToolOutput:
            """Run the tool and convert errors to error text."""
            try:
                return await fn(**kwargs)
            except ToolError as exc:
                return _error(str(exc))
            except Exception:
                return _error(
                    "\u05d0\u05d9\u05e8\u05e2\u05d4 \u05ea\u05e7\u05dc\u05d4 \u05d1\u05dc\u05ea\u05d9 \u05e6\u05e4\u05d5\u05d9\u05d4 \u05d1\u05db\u05dc\u05d9"
                )

        safe.__name__ = fn.__name__
        return safe

    places = ", ".join(TEL_AVIV_PLACES)
    specs: list[tuple[Callable[..., Awaitable[ToolOutput]], str]] = [
        (
            search_parking,
            "\u05d7\u05d9\u05e4\u05d5\u05e9 \u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05d9\u05e2\u05d3: \u05d7\u05e0\u05d9\u05d5\u05e0\u05d9\u05dd \u05e6\u05d9\u05d1\u05d5\u05e8\u05d9\u05d9\u05dd \u05d5\u05d7\u05e0\u05d9\u05d5\u05ea \u05e4\u05e8\u05d8\u05d9\u05d5\u05ea, \u05de\u05d3\u05d5\u05e8\u05d2\u05d9\u05dd. "
            "destination_lat/lon: \u05e7\u05d5\u05d0\u05d5\u05e8\u05d3\u05d9\u05e0\u05d8\u05d5\u05ea \u05d4\u05d9\u05e2\u05d3 (\u05de\u05e7\u05d5\u05de\u05d5\u05ea \u05de\u05d5\u05db\u05e8\u05d9\u05dd: "
            + places
            + "). "
            "radius_m: \u05e8\u05d3\u05d9\u05d5\u05e1 \u05d1\u05de\u05d8\u05e8\u05d9\u05dd. start_at/end_at: \u05d6\u05de\u05e0\u05d9\u05dd \u05d1-ISO 8601 (\u05e9\u05e2\u05d5\u05df \u05d9\u05e9\u05e8\u05d0\u05dc). "
            "include_unknown_price_alternatives: true only if the user explicitly asks to see them. "
            "max_price is the total stay budget in ILS. max_price: \u05ea\u05e7\u05e8\u05ea \u05de\u05d7\u05d9\u05e8 \u05d0\u05d5\u05e4\u05e6\u05d9\u05d5\u05e0\u05dc\u05d9\u05ea.",
        ),
        (
            get_tariff_rules,
            "Current tariffs, tariff notes, and opening hours from the live public-lots API. "
            "lot_id: required live lot identifier from search_parking. Never use static "
            "documents for current prices or opening hours.",
        ),
        (
            search_legal_guidance,
            "Search the sourced legal and regulatory document index for questions about "
            "renting a private or shared parking space, condominium or common-property rights, "
            "building-specific evidence, planning restrictions, permits, and Tel Aviv rules. "
            "question: include the address and known ownership or building-document facts. "
            "This tool provides evidence and missing-document requirements, not legal advice.",
        ),
        (
            get_routine,
            "\u05e9\u05d2\u05e8\u05ea \u05d4\u05e0\u05e1\u05d9\u05e2\u05d5\u05ea \u05d4\u05e9\u05de\u05d5\u05e8\u05d4 \u05e9\u05dc \u05d4\u05de\u05e9\u05ea\u05de\u05e9 \u05d4\u05de\u05d7\u05d5\u05d1\u05e8.",
        ),
        (
            get_quote,
            "\u05d4\u05e6\u05e2\u05ea \u05de\u05d7\u05d9\u05e8 \u05dc\u05d7\u05e0\u05d9\u05d4 \u05e4\u05e8\u05d8\u05d9\u05ea. listing_id: \u05de\u05d6\u05d4\u05d4 \u05d4\u05d7\u05e0\u05d9\u05d4 (listing_id \u05de\u05ea\u05d5\u05e6\u05d0\u05d5\u05ea \u05d4\u05d7\u05d9\u05e4\u05d5\u05e9). "
            "start_at/end_at \u05d1-ISO 8601. \u05d4\u05d4\u05e6\u05e2\u05d4 \u05d0\u05d9\u05e0\u05d4 \u05d4\u05d6\u05de\u05e0\u05d4.",
        ),
        (
            create_hold,
            "\u05de\u05db\u05d9\u05df \u05d4\u05d6\u05de\u05e0\u05d4 \u05dc\u05d0\u05d9\u05e9\u05d5\u05e8 \u05d4\u05de\u05e9\u05ea\u05de\u05e9 (\u05d0\u05d9\u05e0\u05d5 \u05de\u05d1\u05e6\u05e2 \u05d4\u05d6\u05de\u05e0\u05d4). quote_id: \u05de\u05d6\u05d4\u05d4 \u05d4\u05e6\u05e2\u05ea \u05d4\u05de\u05d7\u05d9\u05e8 "
            "\u05de-get_quote. \u05d4\u05e9\u05ea\u05de\u05e9 \u05e8\u05e7 \u05d0\u05d7\u05e8\u05d9 \u05e9\u05d4\u05de\u05e9\u05ea\u05de\u05e9 \u05d1\u05d9\u05e7\u05e9 \u05dc\u05d4\u05d6\u05de\u05d9\u05df.",
        ),
    ]
    return {
        fn.__name__: StructuredTool.from_function(
            coroutine=wrap(fn),
            name=fn.__name__,
            description=desc,
            args_schema=_schema_of(fn),
            response_format="content_and_artifact",
        )
        for fn, desc in specs
    }


def _schema_of(fn: Callable[..., Any]) -> type:
    """Pydantic args schema derived from the original function signature (not the wrapper)."""
    fields: dict[str, Any] = {}
    for name, param in inspect.signature(fn).parameters.items():
        default = ... if param.default is inspect.Parameter.empty else param.default
        fields[name] = (param.annotation, default)
    return create_model(f"{fn.__name__}_args", **fields)
