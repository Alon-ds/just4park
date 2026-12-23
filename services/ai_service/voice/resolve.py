"""Turn a spoken destination into search coordinates.

Known landmarks win without any network call. Everything else goes through place search,
is re-ranked against what was said, checked against the service area and, when close enough,
snapped to a landmark (exact addresses never are). The spoken text is personal data: nothing
here prints or stores it.
"""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from services.ai_service.voice.landmarks import (
    haversine_m,
    match_landmark,
    nearest_landmark,
    normalize_text,
    skeleton,
)
from services.ai_service.voice.places_client import PlaceCandidate, PlaceSearcher

Confidence = Literal["high", "medium", "low"]

MIN_TOKEN_LEN = 3
SAME_PLACE_M = 400
MAX_CANDIDATES = 3
EXACT_ADDRESS = "PointAddress"
PRECISE_PLACE_TYPES = frozenset({EXACT_ADDRESS, "Street"})
COUNTRY = "ישראל"
_POSTAL_CODE = re.compile(r"\b\d{5,7}\b")


class ResolvedCandidate(BaseModel):
    label: str
    latitude: float
    longitude: float


class Resolution(BaseModel):
    status: Literal["resolved", "ambiguous", "not_found", "out_of_area"]
    label: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    source: Literal["landmark", "geocoded", "snapped"] | None = None
    spoken_as: str | None = None
    distance_to_landmark_m: int | None = None
    confidence: Confidence
    candidates: list[ResolvedCandidate] = []


@dataclass(frozen=True)
class ResolveConfig:
    snap_radius_m: int
    center_lat: float
    center_lon: float
    service_radius_m: int


@dataclass(frozen=True)
class _Ranked:
    place: PlaceCandidate
    label: str
    score: int

    @property
    def label_key(self) -> tuple[str, ...]:
        return tuple(skeleton(t) for t in normalize_text(self.label).split())

    @property
    def confidence(self) -> Confidence:
        if self.score == 0:
            return "low"
        return "high" if self.place.place_type in PRECISE_PLACE_TYPES else "medium"

    def distance_m(self, lat: float, lon: float) -> float:
        return haversine_m(lat, lon, self.place.lat, self.place.lon)


def _label_with_city(address: str) -> str:
    """The address without postal code and country: "Herzl 5, Ramat Gan"."""
    first, *rest = (part.strip() for part in address.split(","))
    if rest and rest[-1] == COUNTRY:
        rest.pop()
    rest = [_POSTAL_CODE.sub("", part).strip() for part in rest]
    return ", ".join(part for part in (first, *rest) if part)


def _match_tokens(text: str) -> frozenset[str]:
    return frozenset(skeleton(t) for t in normalize_text(text).split() if len(t) >= MIN_TOKEN_LEN)


def _rank(text: str, places: list[PlaceCandidate]) -> list[_Ranked]:
    """Best overlap with the query first; ties keep the search order.

    The raw title can be garbled, so a place without an address label is dropped.
    """
    wanted = _match_tokens(text)
    ranked = []
    for place in places:
        label = place.label.split(",", 1)[0].strip()
        if label:
            ranked.append(_Ranked(place, label, len(wanted & _match_tokens(place.label))))
    return sorted(ranked, key=lambda r: r.score, reverse=True)


def _same_name_elsewhere(best: _Ranked, others: list[_Ranked]) -> list[ResolvedCandidate]:
    """The places to choose from when the runner-up is a different place with the same name.

    A better score settles it: "Herzl 5 Tel Aviv" names the city, so Ramat Gan is no rival.
    """

    def is_rival(other: _Ranked) -> bool:
        return other.score == best.score and other.label_key == best.label_key

    def is_apart(a: _Ranked, b: _Ranked) -> bool:
        return a.distance_m(b.place.lat, b.place.lon) > SAME_PLACE_M

    if not others or not is_rival(others[0]) or not is_apart(best, others[0]):
        return []
    distinct = [best]
    for other in others:
        if is_rival(other) and all(is_apart(other, kept) for kept in distinct):
            distinct.append(other)
    return [
        ResolvedCandidate(
            label=_label_with_city(r.place.label),
            latitude=r.place.lat,
            longitude=r.place.lon,
        )
        for r in distinct[:MAX_CANDIDATES]
    ]


async def resolve_destination(
    text: str, searcher: PlaceSearcher, config: ResolveConfig
) -> Resolution:
    """Resolve what was said to one place. `PlaceSearchError` propagates to the caller."""
    landmark = match_landmark(text)
    if landmark is not None:
        return Resolution(
            status="resolved",
            label=landmark.name,
            latitude=landmark.lat,
            longitude=landmark.lon,
            source="landmark",
            confidence="high",
        )

    ranked = _rank(text, await searcher.search(text, config.center_lat, config.center_lon))
    if not ranked:
        return Resolution(status="not_found", confidence="low")

    def in_area(r: _Ranked) -> bool:
        return r.distance_m(config.center_lat, config.center_lon) <= config.service_radius_m

    best, *others = ranked
    if not in_area(best):
        return Resolution(status="out_of_area", label=best.label, confidence=best.confidence)

    choices = _same_name_elsewhere(best, [r for r in others if in_area(r)])
    if choices:
        return Resolution(
            status="ambiguous", label=best.label, confidence="low", candidates=choices
        )

    # A house number is already as precise as it gets; moving it would only lose accuracy.
    nearby = (
        None
        if best.place.place_type == EXACT_ADDRESS
        else nearest_landmark(best.place.lat, best.place.lon, config.snap_radius_m)
    )
    if nearby is not None:
        landmark, distance = nearby
        return Resolution(
            status="resolved",
            label=landmark.name,
            latitude=landmark.lat,
            longitude=landmark.lon,
            source="snapped",
            spoken_as=best.label,
            distance_to_landmark_m=round(distance),
            confidence=best.confidence,
        )
    return Resolution(
        status="resolved",
        label=best.label,
        latitude=best.place.lat,
        longitude=best.place.lon,
        source="geocoded",
        confidence=best.confidence,
    )
