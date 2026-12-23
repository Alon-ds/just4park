"""Amazon Location Places adapter (SearchText) for resolving spoken streets and addresses.

The client is built per call so refreshed credentials are picked up. Error messages never
include the query text, and neither queries nor results are logged.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from botocore.exceptions import BotoCoreError, ClientError

COUNTRY_FILTER = {"IncludeCountries": ["ISR"]}


@dataclass(frozen=True)
class PlaceCandidate:
    title: str
    label: str
    place_type: str
    lat: float
    lon: float


class PlaceSearchError(Exception):
    pass


class PlaceSearcher(Protocol):
    async def search(
        self, text: str, bias_lat: float, bias_lon: float, max_results: int = 5
    ) -> list[PlaceCandidate]: ...


def make_places_client(region: str) -> Any:
    import boto3
    from botocore.config import Config

    return boto3.client(
        "geo-places",
        region_name=region,
        config=Config(
            connect_timeout=3,
            read_timeout=5,
            retries={"total_max_attempts": 1, "mode": "standard"},
        ),
    )


def _to_candidate(item: dict[str, Any]) -> PlaceCandidate | None:
    position = item.get("Position")
    if not position or len(position) < 2:
        return None
    address = item.get("Address") or {}
    return PlaceCandidate(
        title=str(item.get("Title") or ""),
        label=str(address.get("Label") or ""),
        place_type=str(item.get("PlaceType") or ""),
        lat=float(position[1]),
        lon=float(position[0]),
    )


class AmazonPlaceSearcher:
    def __init__(self, region: str, client_factory: Callable[[], Any] | None = None) -> None:
        self._region = region
        self._client_factory = client_factory or (lambda: make_places_client(region))

    async def search(
        self, text: str, bias_lat: float, bias_lon: float, max_results: int = 5
    ) -> list[PlaceCandidate]:
        try:
            client = self._client_factory()
            response = await asyncio.to_thread(
                client.search_text,
                QueryText=text,
                BiasPosition=[bias_lon, bias_lat],
                Filter=COUNTRY_FILTER,
                Language="he",
                MaxResults=max_results,
            )
        except (ClientError, BotoCoreError) as exc:
            code = ""
            if isinstance(exc, ClientError):
                code = f" ({exc.response.get('Error', {}).get('Code', '')})"
            raise PlaceSearchError(f"place search failed{code}") from None
        candidates = (_to_candidate(item) for item in response.get("ResultItems") or [])
        return [c for c in candidates if c is not None]
