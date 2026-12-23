"""Turn a spoken destination into search coordinates.

Known landmarks win without any network call. Everything else goes through place search,
is re-ranked against what was said, checked against the service area and, when close enough,
snapped to a landmark (exact addresses never are). The spoken text is personal data: nothing
here prints or stores it.
"""

import re
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from services.ai_service.voice.landmarks import (
    GENERIC_WORDS,
    haversine_m,
    match_landmark,
    nearest_landmark,
    normalize_text,
    skeleton,
)
from services.ai_service.voice.places_client import PlaceCandidate, PlaceSearcher

Confidence = Literal["high", "medium", "low"]

MIN_WORD_LEN = 2
MIN_DISTINCTIVE_LEN = 3
MIN_FUZZY_STRIPPED_LEN = 4
SAME_PLACE_M = 400
MAX_CANDIDATES = 3
EXACT_ADDRESS = "PointAddress"
PRECISE_PLACE_TYPES = frozenset({EXACT_ADDRESS, "Street"})
COUNTRY = "ישראל"
ATTACHED_PREFIXES = "בלמהוש"
# House numbers may carry an entrance letter: "12א", "5b".
_NUMBER = re.compile(r"\d+[א-תa-z]?")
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
    primary: int  # query words found in the place name (before the first comma)
    secondary: int  # query words found in the rest of the address (the city)
    number_match: int  # house numbers in the name; a tie-break, never evidence on its own
    in_area: bool
    as_said: int  # matches that did not need a prefix letter removed; the last tie-break
    complete: bool  # every distinctive query word appears somewhere in the address
    has_numbers: bool  # every spoken house number is in the name

    @property
    def score(self) -> tuple[bool, int, int, int]:
        # Completeness first: a two-word city matches more words than the street that was asked for.
        full_match = self.complete and self.primary > 0
        return full_match, self.primary, self.secondary, self.number_match

    @property
    def label_key(self) -> tuple[str, ...]:
        return tuple(skeleton(t) for t in normalize_text(self.label).split())

    @property
    def confidence(self) -> Confidence:
        if self.primary == 0 or not self.complete:
            return "low"
        precise = self.place.place_type in PRECISE_PLACE_TYPES and self.has_numbers
        return "high" if precise else "medium"


def _label_with_city(address: str) -> str:
    """The address without postal code and country: "Herzl 5, Ramat Gan"."""
    first, *rest = (part.strip() for part in address.split(","))
    if rest and rest[-1] == COUNTRY:
        rest.pop()
    rest = [_POSTAL_CODE.sub("", part).strip() for part in rest]
    return ", ".join(part for part in (first, *rest) if part)


@dataclass(frozen=True)
class _Word:
    """A query word as said, and without its first letter when that may be a prefix."""

    as_said: str
    stripped: str | None

    @property
    def distinctive(self) -> bool:
        return len(self.as_said) >= MIN_DISTINCTIVE_LEN

    def is_as_said_in(self, tokens: AbstractSet[str]) -> bool:
        return skeleton(self.as_said) in {skeleton(token) for token in tokens}

    def is_in(self, tokens: AbstractSet[str]) -> bool:
        if self.is_as_said_in(tokens):
            return True
        if self.stripped is None:
            return False
        # A short remainder is compared literally: by skeleton "בגין" would become "גן".
        if len(self.stripped) < MIN_FUZZY_STRIPPED_LEN:
            return self.stripped in tokens
        return skeleton(self.stripped) in {skeleton(token) for token in tokens}


def _is_number(token: str) -> bool:
    return _NUMBER.fullmatch(token) is not None


def _query_words(text: str) -> list[_Word]:
    words = []
    for token in normalize_text(text).split():
        if len(token) < MIN_WORD_LEN or _is_number(token):
            continue
        has_prefix = token[0] in ATTACHED_PREFIXES and len(token) > MIN_WORD_LEN
        stripped = token[1:] if has_prefix else None
        word = _Word(token, stripped)
        if not word.is_in(GENERIC_WORDS):
            words.append(word)
    return list(dict.fromkeys(words))


def _numbers(text: str) -> set[str]:
    return {token for token in normalize_text(text).split() if _is_number(token)}


def _rank(text: str, places: list[PlaceCandidate], config: ResolveConfig) -> list[_Ranked]:
    """Places matching every spoken word first, then by name, city, house number, in-area
    and words matched as said.

    Remaining ties keep the search order.

    The raw title can be garbled, so a place without an address label is dropped.
    """
    words, numbers = _query_words(text), _numbers(text)
    distinctive = {word for word in words if word.distinctive}
    ranked = []
    for place in places:
        name, _, rest = place.label.partition(",")
        if not name.strip():
            continue
        name_tokens, rest_tokens = (set(normalize_text(part).split()) for part in (name, rest))
        in_name = {word for word in words if word.is_in(name_tokens)}
        in_rest = {word for word in words if word.is_in(rest_tokens)}
        as_said = [w for w in words for part in (name_tokens, rest_tokens) if w.is_as_said_in(part)]
        name_numbers = _numbers(name)
        from_center = haversine_m(config.center_lat, config.center_lon, place.lat, place.lon)
        ranked.append(
            _Ranked(
                place=place,
                label=name.strip(),
                primary=len(in_name),
                secondary=len(in_rest),
                number_match=len(numbers & name_numbers),
                in_area=from_center <= config.service_radius_m,
                as_said=len(as_said),
                complete=distinctive <= in_name | in_rest,
                has_numbers=numbers <= name_numbers,
            )
        )
    return sorted(ranked, key=lambda r: (*r.score, r.in_area, r.as_said), reverse=True)


def _same_name_elsewhere(best: _Ranked, others: list[_Ranked]) -> list[ResolvedCandidate]:
    """The places to choose from when another place far away has the same name.

    A better score settles it: "Herzl 5 Tel Aviv" names the city, so Ramat Gan is no rival.
    """

    def is_rival(other: _Ranked) -> bool:
        same_score = (other.score, other.as_said) == (best.score, best.as_said)
        return same_score and other.label_key == best.label_key

    def is_apart(a: _Ranked, b: _Ranked) -> bool:
        return haversine_m(a.place.lat, a.place.lon, b.place.lat, b.place.lon) > SAME_PLACE_M

    # The search can return one address twice; an identical full label is the same place.
    by_address: dict[str, _Ranked] = {best.place.label: best}
    for other in others:
        by_address.setdefault(other.place.label, other)
    others = list(by_address.values())[1:]
    if best.primary == 0 or not others:
        return []
    distinct = [best]
    for other in others:
        if is_rival(other) and all(is_apart(other, kept) for kept in distinct):
            distinct.append(other)
    if len(distinct) == 1:
        return []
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

    ranked = _rank(text, await searcher.search(text, config.center_lat, config.center_lon), config)
    if not ranked:
        return Resolution(status="not_found", confidence="low")

    best, *others = ranked
    if not best.in_area:
        return Resolution(status="out_of_area", label=best.label, confidence=best.confidence)

    choices = _same_name_elsewhere(best, [r for r in others if r.in_area])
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
