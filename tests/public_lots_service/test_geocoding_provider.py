from typing import Any

import pytest

from services.public_lots_service.services.geocoding_provider import (
    AmazonPlacesV2Provider,
    MockGeocodingProvider,
)


class FakePlacesClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def autocomplete(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("autocomplete", kwargs))
        return {"ResultItems": [{"PlaceId": "place-1", "Title": "Holon, Israel"}]}

    def geocode(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("geocode", kwargs))
        return {
            "ResultItems": [
                {"PlaceId": "place-1", "Title": "Holon, Israel", "Position": [34.7722, 32.0117]}
            ]
        }

    def get_place(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("get_place", kwargs))
        return {
            "PlaceId": kwargs["PlaceId"],
            "Title": "Holon, Israel",
            "Position": [34.7722, 32.0117],
        }

    def reverse_geocode(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("reverse_geocode", kwargs))
        return {"ResultItems": [{"Title": "Holon, Israel", "Position": [34.7722, 32.0117]}]}


def test_places_v2_suggestion_resolves_selected_place_for_coordinates() -> None:
    client = FakePlacesClient()
    provider = AmazonPlacesV2Provider(client)

    suggestion = provider.suggest("Holon", "en")[0]
    resolved = provider.resolve_place(suggestion.place_id or "", "en")

    assert suggestion.label == "Holon, Israel"
    assert suggestion.lat is None and suggestion.lon is None
    assert (resolved.lat, resolved.lon) == (32.0117, 34.7722)
    assert client.calls[0] == (
        "autocomplete",
        {
            "QueryText": "Holon",
            "Filter": {"IncludeCountries": ["ISR"]},
            "Language": "en",
            "MaxResults": 6,
        },
    )


def test_places_v2_forward_and_reverse_geocoding_use_longitude_latitude_order() -> None:
    client = FakePlacesClient()
    provider = AmazonPlacesV2Provider(client)

    forward = provider.forward_geocode("Holon", "en")[0]
    reverse = provider.reverse_geocode(32.0117, 34.7722, "en")

    assert (forward.lat, forward.lon) == (32.0117, 34.7722)
    assert client.calls[-1][1]["QueryPosition"] == [34.7722, 32.0117]
    assert reverse.label == "Holon, Israel"


@pytest.mark.parametrize(
    "query,expected", [("rishon", "fixture-rishon"), ("haifa", "fixture-haifa")]
)
def test_mock_provider_supports_repeatable_out_of_city_search(query: str, expected: str) -> None:
    results = MockGeocodingProvider().suggest(query, "en")
    assert [place.place_id for place in results] == [expected]
