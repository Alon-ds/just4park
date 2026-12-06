"""Server-side Amazon Location Places V2 adapter and deterministic test provider."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from services.shared.config import settings
from services.shared.errors import AppError


class PlacesClient(Protocol):
    def autocomplete(self, **kwargs: Any) -> dict[str, Any]: ...

    def geocode(self, **kwargs: Any) -> dict[str, Any]: ...

    def reverse_geocode(self, **kwargs: Any) -> dict[str, Any]: ...

    def get_place(self, **kwargs: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class PlaceSuggestion:
    label: str
    place_id: str | None
    lat: float | None = None
    lon: float | None = None


class GeocodingProvider(Protocol):
    def suggest(self, query: str, language: str = "he") -> list[PlaceSuggestion]: ...

    def forward_geocode(self, query: str, language: str = "he") -> list[PlaceSuggestion]: ...

    def resolve_place(self, place_id: str, language: str = "he") -> PlaceSuggestion: ...

    def reverse_geocode(self, lat: float, lon: float, language: str = "he") -> PlaceSuggestion: ...


class AmazonPlacesV2Provider:
    def __init__(self, client: PlacesClient) -> None:
        self._client = client

    @staticmethod
    def _result(item: dict[str, Any]) -> PlaceSuggestion:
        position = item.get("Position")
        return PlaceSuggestion(
            label=str(item.get("Title") or item.get("Address", {}).get("Label") or ""),
            place_id=item.get("PlaceId"),
            lat=float(position[1]) if position and len(position) == 2 else None,
            lon=float(position[0]) if position and len(position) == 2 else None,
        )

    def suggest(self, query: str, language: str = "he") -> list[PlaceSuggestion]:
        response = self._call(
            self._client.autocomplete,
            QueryText=query,
            Filter={"IncludeCountries": ["ISR"]},
            Language=language,
            MaxResults=6,
        )
        # Autocomplete supplies place IDs and labels, but generally no coordinates.
        return [self._result(item) for item in response.get("ResultItems", [])]

    def forward_geocode(self, query: str, language: str = "he") -> list[PlaceSuggestion]:
        response = self._call(
            self._client.geocode,
            QueryText=query,
            Filter={"IncludeCountries": ["ISR"]},
            Language=language,
            MaxResults=5,
        )
        return [self._result(item) for item in response.get("ResultItems", [])]

    def resolve_place(self, place_id: str, language: str = "he") -> PlaceSuggestion:
        return self._result(self._call(self._client.get_place, PlaceId=place_id, Language=language))

    def reverse_geocode(self, lat: float, lon: float, language: str = "he") -> PlaceSuggestion:
        response = self._call(
            self._client.reverse_geocode, QueryPosition=[lon, lat], Language=language, MaxResults=1
        )
        items = response.get("ResultItems", [])
        if not items:
            raise AppError("GEOCODING_NO_RESULT", "No address found for the selected point", 404)
        return self._result(items[0])

    @staticmethod
    def _call(operation: Any, **kwargs: Any) -> dict[str, Any]:
        try:
            return operation(**kwargs)
        except (BotoCoreError, ClientError) as exc:
            raise AppError(
                "GEOCODING_UNAVAILABLE", "Address search is temporarily unavailable", 503
            ) from exc


class MockGeocodingProvider:
    """Small reproducible fixture provider for local browser and API tests."""

    FIXTURES = (
        PlaceSuggestion("Rishon LeZion, Israel", "fixture-rishon", 31.9730, 34.7925),
        PlaceSuggestion("Holon, Israel", "fixture-holon", 32.0117, 34.7722),
        PlaceSuggestion("Jerusalem, Israel", "fixture-jerusalem", 31.7683, 35.2137),
        PlaceSuggestion("Haifa, Israel", "fixture-haifa", 32.7940, 34.9896),
        PlaceSuggestion("Cameri Theatre, Tel Aviv", "fixture-cameri", 32.0719, 34.7773),
    )

    def suggest(self, query: str, language: str = "he") -> list[PlaceSuggestion]:
        del language
        normalized = query.casefold().strip()
        return [place for place in self.FIXTURES if normalized in place.label.casefold()]

    def forward_geocode(self, query: str, language: str = "he") -> list[PlaceSuggestion]:
        return self.suggest(query, language)

    def resolve_place(self, place_id: str, language: str = "he") -> PlaceSuggestion:
        del language
        for place in self.FIXTURES:
            if place.place_id == place_id:
                return place
        raise AppError("GEOCODING_NO_RESULT", "No matching place found", 404)

    def reverse_geocode(self, lat: float, lon: float, language: str = "he") -> PlaceSuggestion:
        return PlaceSuggestion("Selected map location", None, lat, lon)


def make_places_provider() -> GeocodingProvider:
    if settings.GEOCODING_PROVIDER == "mock":
        if settings.ENV != "dev":
            raise AppError("GEOCODING_DISABLED", "Mock geocoding is restricted to development", 503)
        return MockGeocodingProvider()
    if settings.GEOCODING_PROVIDER != "amazon_places_v2" or not settings.AMAZON_PLACES_ENABLED:
        raise AppError("GEOCODING_DISABLED", "Address search is disabled by server policy", 503)
    try:
        client = boto3.client(
            "geo-places",
            region_name=settings.AWS_REGION,
            config=Config(connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 1}),
        )
    except (BotoCoreError, ClientError, ValueError) as exc:
        raise AppError("GEOCODING_UNAVAILABLE", "Address search is unavailable", 503) from exc
    return AmazonPlacesV2Provider(client)
