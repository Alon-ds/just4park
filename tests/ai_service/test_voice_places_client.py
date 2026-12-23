import json
import threading
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from services.ai_service.voice.places_client import (
    AmazonPlaceSearcher,
    PlaceCandidate,
    PlaceSearchError,
)

FIXTURES = json.loads(
    (Path(__file__).parent / "fixtures" / "location_places_samples.json").read_text(
        encoding="utf-8"
    )
)


class FakeClient:
    def __init__(self, items=None, error=None):
        self.calls: list[dict] = []
        self._items = items or []
        self._error = error

    def search_text(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return {"ResultItems": self._items}


async def test_search_sends_expected_parameters():
    fake = FakeClient()
    searcher = AmazonPlaceSearcher("us-east-1", client_factory=lambda: fake)
    await searcher.search("בוגרשוב", 32.0777, 34.7745)
    call = fake.calls[0]
    assert call["QueryText"] == "בוגרשוב"
    assert call["BiasPosition"] == [34.7745, 32.0777]
    assert call["Filter"] == {"IncludeCountries": ["ISR"]}
    assert call["Language"] == "he"
    assert call["MaxResults"] == 5


async def test_maps_items():
    fake = FakeClient(items=FIXTURES["רחוב בוגרשוב"])
    searcher = AmazonPlaceSearcher("us-east-1", client_factory=lambda: fake)
    result = await searcher.search("רחוב בוגרשוב", 32.0777, 34.7745)
    assert len(result) == 1
    assert isinstance(result[0], PlaceCandidate)
    assert result[0].lat == 32.0761
    assert result[0].lon == 34.77109
    assert result[0].place_type == "PointOfInterest"
    assert result[0].title == "רחוב בוגרשוב"


async def test_empty_results_returns_empty_list():
    searcher = AmazonPlaceSearcher("us-east-1", client_factory=lambda: FakeClient())
    assert await searcher.search("x", 32.0, 34.0) == []


async def test_client_error_raises_place_search_error_without_query():
    err = ClientError(
        {"Error": {"Code": "ThrottlingException", "Message": "secret-q"}}, "SearchText"
    )
    searcher = AmazonPlaceSearcher("us-east-1", client_factory=lambda: FakeClient(error=err))
    with pytest.raises(PlaceSearchError) as exc:
        await searcher.search("secret-q", 32.0, 34.0)
    assert "secret-q" not in str(exc.value)


async def test_client_is_built_outside_the_event_loop_for_every_search():
    # Per search, so refreshed credentials are used; in a thread, because it takes a while.
    built_in: list[int] = []

    def factory():
        built_in.append(threading.get_ident())
        return FakeClient()

    searcher = AmazonPlaceSearcher("us-east-1", client_factory=factory)
    await searcher.search("x", 32.0, 34.0)
    await searcher.search("x", 32.0, 34.0)
    assert len(built_in) == 2
    assert threading.get_ident() not in built_in


@pytest.mark.parametrize(
    "item",
    [
        {"Title": "secret-q", "Position": ["secret-q", 32.0]},
        {"Title": "secret-q", "Position": [None, None]},
        {"Title": "secret-q", "Position": [float("nan"), 32.0]},
        {"Title": "secret-q", "Position": 5},
        {"Title": "secret-q", "Position": [34.7, 32.0], "Address": "secret-q"},
        "secret-q",
    ],
)
async def test_malformed_answer_raises_place_search_error_without_its_content(item):
    searcher = AmazonPlaceSearcher("us-east-1", client_factory=lambda: FakeClient(items=[item]))
    with pytest.raises(PlaceSearchError) as exc:
        await searcher.search("secret-q", 32.0, 34.0)
    assert "secret-q" not in str(exc.value)
    assert exc.value.__suppress_context__
