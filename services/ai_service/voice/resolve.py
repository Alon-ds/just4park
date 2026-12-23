"""Turn a spoken destination into search coordinates.

Known landmarks win without any network call. Everything else goes through place search,
is re-ranked against what was said, checked against the service area and, when close enough,
snapped to a landmark (exact addresses and places found by name never are). The spoken text is personal data: nothing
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
    number_tokens,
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
CITY = "Locality"
NAMED_PLACE_TYPES = frozenset({"PointOfInterest", "District"})
PRECISE_PLACE_TYPES = frozenset({EXACT_ADDRESS, "Street"})
COUNTRY = "ישראל"
HOME_CITY = "תל אביב"
# As Amazon spells it. The short name is also its administrative district, so searching with it
# returns places in Herzliya or Givatayim and can miss the city altogether.
HOME_CITY_OFFICIAL = "תל אביב - יפו"
ATTACHED_PREFIXES = "בלמהוש"
# Amazon's Hebrew search finds "פלורנטין" but not "רחוב פלורנטין".
_STREET_WORD = re.compile(r"\b[בלמהוש]?רחוב\b")
_HOME_CITY_SAID = re.compile(r"תל[\s-]+אביב(\s*-?\s*יפו)?")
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
    complete: (
        bool  # every distinctive query word is in the address, and Tel Aviv, if said, is its city
    )
    has_numbers: bool  # every spoken house number is in the name
    is_named_city: bool  # a city, and its name is all that was said

    @property
    def full_match(self) -> bool:
        return self.complete and self.primary > 0

    @property
    def score(self) -> tuple[bool, int, int, int, bool]:
        # Full match first: a two-word city matches more words than the street that was asked for.
        # The named city last: "Jerusalem" is the city, not Jerusalem Street in Bat Yam.
        return (
            self.full_match,
            self.primary,
            self.secondary,
            self.number_match,
            self.is_named_city,
        )

    @property
    def in_home_city(self) -> bool:
        return _is_in_home_city(self.place)

    @property
    def is_exact_place(self) -> bool:
        """Moving it to a landmark would only lose accuracy.

        A house number, or a place found by its own name. Streets are long, so they do move, also
        when the search lists them as a point of interest called "רחוב ...".
        """
        if self.place.place_type == EXACT_ADDRESS:
            return True
        is_street = any(token in GENERIC_WORDS for token in normalize_text(self.label).split())
        return self.place.place_type in NAMED_PLACE_TYPES and self.full_match and not is_street

    @property
    def label_key(self) -> tuple[str, ...]:
        return tuple(skeleton(t) for t in normalize_text(self.label).split())

    @property
    def name_key(self) -> tuple[str, ...]:
        """The label without its street word: "שדרות רוטשילד 10" is also "רוטשילד 10"."""
        tokens = normalize_text(self.label).split()
        return tuple(skeleton(t) for t in tokens if t not in GENERIC_WORDS)

    @property
    def confidence(self) -> Confidence:
        if self.primary == 0 or not self.complete:
            return "low"
        precise = self.place.place_type in PRECISE_PLACE_TYPES and self.has_numbers
        return "high" if precise else "medium"


def _address_parts(address: str) -> tuple[str, list[str]]:
    """The place name, and the rest up to the city, without postal code, district and country.

    "גורדון, הרצליה, תל אביב, ישראל" is in Herzliya: a bare "תל אביב" after a city is the
    administrative district.
    """
    name, *rest = (part.strip() for part in address.split(","))
    if rest and rest[-1] == COUNTRY:
        rest.pop()
    rest = [part for part in (_POSTAL_CODE.sub("", part).strip() for part in rest) if part]
    if len(rest) > 1 and rest[-1] == HOME_CITY:
        rest.pop()
    return name, rest


def _is_in_home_city(place: PlaceCandidate) -> bool:
    name, rest = _address_parts(place.label)
    city = rest[-1] if rest else name if place.place_type == CITY else ""
    return normalize_text(city).startswith(HOME_CITY)


def _label_with_city(address: str) -> str:
    """The address without postal code, district and country: "Herzl 5, Ramat Gan"."""
    name, rest = _address_parts(address)
    return ", ".join((name, *rest))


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


def _query_words(text: str) -> list[_Word]:
    words, numbers = [], number_tokens(text)
    for token in normalize_text(text).split():
        if len(token) < MIN_WORD_LEN or token in numbers:
            continue
        has_prefix = token[0] in ATTACHED_PREFIXES and len(token) > MIN_WORD_LEN
        stripped = token[1:] if has_prefix else None
        word = _Word(token, stripped)
        if not word.is_in(GENERIC_WORDS):
            words.append(word)
    return list(dict.fromkeys(words))


def _is_whole_query(text: str, name: str) -> bool:
    """The name is everything that was said, give or take an attached prefix letter."""
    said, name = normalize_text(text), normalize_text(name)
    return name in (said, said[1:] if said[:1] in ATTACHED_PREFIXES else said)


def _rank(text: str, places: list[PlaceCandidate], config: ResolveConfig) -> list[_Ranked]:
    """Places matching every spoken word first, then by name, city, house number, the bare
    name of a city, in-area and words matched as said.

    Remaining ties keep the search order.

    The raw title can be garbled, so a place without an address label is dropped.
    """
    words, numbers = _query_words(text), number_tokens(text)
    distinctive = {word for word in words if word.distinctive}
    names_home = _names_home_city(text)
    ranked = []
    for place in places:
        name, rest = _address_parts(place.label)
        if not name:
            continue
        name_tokens, rest_tokens = (
            set(normalize_text(part).split()) for part in (name, " ".join(rest))
        )
        in_name = {word for word in words if word.is_in(name_tokens)}
        in_rest = {word for word in words if word.is_in(rest_tokens)}
        as_said = [w for w in words for part in (name_tokens, rest_tokens) if w.is_as_said_in(part)]
        name_numbers = number_tokens(name)
        from_center = haversine_m(config.center_lat, config.center_lon, place.lat, place.lon)
        ranked.append(
            _Ranked(
                place=place,
                label=name,
                primary=len(in_name),
                secondary=len(in_rest),
                number_match=len(numbers & name_numbers),
                in_area=from_center <= config.service_radius_m,
                as_said=len(as_said),
                complete=distinctive <= in_name | in_rest
                and (not names_home or _is_in_home_city(place)),
                has_numbers=numbers <= name_numbers,
                is_named_city=place.place_type == CITY and _is_whole_query(text, name),
            )
        )
    return sorted(ranked, key=lambda r: (*r.score, r.in_area, r.as_said), reverse=True)


def _is_apart(a: _Ranked, b: _Ranked) -> bool:
    return haversine_m(a.place.lat, a.place.lon, b.place.lat, b.place.lon) > SAME_PLACE_M


def _most_central(best: _Ranked, others: list[_Ranked], config: ResolveConfig) -> _Ranked | None:
    """When no city was named and the name exists in several, the one nearest the center.

    None when there is nothing to choose from.
    """
    if best.primary == 0 or best.secondary > 0 or best.is_named_city:
        return None
    rivals = [
        other
        for other in others
        if other.name_key == best.name_key
        and other.place.label != best.place.label
        and _is_apart(best, other)
    ]
    if not rivals:
        return None
    return min(
        (best, *rivals),
        key=lambda r: haversine_m(config.center_lat, config.center_lon, r.place.lat, r.place.lon),
    )


def _same_name_elsewhere(best: _Ranked, others: list[_Ranked]) -> list[ResolvedCandidate]:
    """The places to choose from when the named city has the same name twice, far apart.

    A better score settles it: "Herzl 5 Tel Aviv" names the city, so Ramat Gan is no rival.
    """

    def is_rival(other: _Ranked) -> bool:
        same_score = (other.score, other.as_said) == (best.score, best.as_said)
        return same_score and other.label_key == best.label_key

    # The search can return one address twice; an identical full label is the same place.
    by_address: dict[str, _Ranked] = {best.place.label: best}
    for other in others:
        by_address.setdefault(other.place.label, other)
    others = list(by_address.values())[1:]
    if best.primary == 0 or not others:
        return []
    distinct = [best]
    for other in others:
        if is_rival(other) and all(_is_apart(other, kept) for kept in distinct):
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


def _names_home_city(text: str) -> bool:
    return HOME_CITY in normalize_text(text)


def _home_city_queries(text: str) -> list[str]:
    """What to search, in order, when the text as said did not find the place in the home city."""
    words = _STREET_WORD.sub("", text).split()
    if not _names_home_city(text):
        return [" ".join((*words, HOME_CITY_OFFICIAL))]
    # The number may be what is missing there: its street beats the number in another city.
    street = [word for word in words if not number_tokens(word)]
    queries = [_HOME_CITY_SAID.sub(HOME_CITY_OFFICIAL, " ".join(w)) for w in (words, street)]
    said = normalize_text(text)
    return [query for query in dict.fromkeys(queries) if normalize_text(query) != said]


def _may_be_missing_from_home_city(text: str, ranked: list[_Ranked]) -> bool:
    """Whether the search may have overlooked the home city.

    It sometimes returns only a same-named street in another city, or something unrelated.
    """
    best = ranked[0]
    if best.is_named_city or any(r.full_match and r.in_home_city for r in ranked):
        return False
    if _names_home_city(text):
        return True
    if best.primary > 0 and best.secondary > 0:  # another city was named
        return False
    return not best.full_match or best.place.place_type in PRECISE_PLACE_TYPES


async def _search(text: str, searcher: PlaceSearcher, config: ResolveConfig) -> list[_Ranked]:
    """Ranked places; searching again in the home city counts only when it matches fully.

    Its home results then lead, and the rest stay so that same-named places are still noticed.
    """
    center = config.center_lat, config.center_lon
    ranked = _rank(text, await searcher.search(text, *center), config)
    if not ranked or not _may_be_missing_from_home_city(text, ranked):
        return ranked
    names_home = _names_home_city(text)
    for query in _home_city_queries(text):
        found = _rank(text, await searcher.search(query, *center), config)
        at_home = [r for r in found if r.full_match and r.in_home_city]
        if at_home and (names_home or at_home[0].number_match >= ranked[0].number_match):
            return [*at_home, *(r for r in (*found, *ranked) if r not in at_home)]
    return ranked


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

    ranked = await _search(text, searcher, config)
    if not ranked:
        return Resolution(status="not_found", confidence="low")

    best, *others = ranked
    if not best.in_area:
        return Resolution(status="out_of_area", label=best.label, confidence=best.confidence)

    others = [r for r in others if r.in_area]
    label, confidence = best.label, best.confidence
    if _names_home_city(text) and not best.in_home_city:
        label = _label_with_city(best.place.label)
    central = _most_central(best, others, config)
    if central is not None:
        # A guess, however exact the address: low makes every client ask before searching.
        best, confidence = central, "low"
        label = _label_with_city(best.place.label)
    elif choices := _same_name_elsewhere(best, others):
        return Resolution(
            status="ambiguous", label=best.label, confidence="low", candidates=choices
        )

    nearby = (
        None
        if best.is_exact_place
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
            confidence=confidence,
        )
    return Resolution(
        status="resolved",
        label=label,
        latitude=best.place.lat,
        longitude=best.place.lon,
        source="geocoded",
        confidence=confidence,
    )
