"""Read the addresses that place search returns and rank them against what was said.

The spoken text is personal data: nothing here prints or stores it.
"""

import re
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Literal

from services.ai_service.voice.landmarks import (
    GENERIC_WORDS,
    haversine_m,
    normalize_text,
    number_tokens,
    skeleton,
)
from services.ai_service.voice.places_client import PlaceCandidate

Confidence = Literal["high", "medium", "low"]

MIN_WORD_LEN = 2
MIN_DISTINCTIVE_LEN = 3
MIN_FUZZY_STRIPPED_LEN = 4
SAME_PLACE_M = 400
EXACT_ADDRESS = "PointAddress"
CITY = "Locality"
NAMED_PLACE_TYPES = frozenset({"PointOfInterest", "District"})
PRECISE_PLACE_TYPES = frozenset({EXACT_ADDRESS, "Street"})
COUNTRY = "ישראל"
HOME_CITY = "תל אביב"
ATTACHED_PREFIXES = "בלמהוש"
_POSTAL_CODE = re.compile(r"\b\d{5,7}\b")


@dataclass(frozen=True)
class ResolveConfig:
    snap_radius_m: int
    center_lat: float
    center_lon: float
    service_radius_m: int


@dataclass(frozen=True)
class RankedPlace:
    place: PlaceCandidate
    label: str
    primary: int  # query words found in the place name (before the first comma)
    secondary: int  # query words found in the rest of the address (the city)
    number_match: int  # house numbers in the name; a tie-break, never evidence on its own
    from_center_m: float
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


def label_with_city(address: str) -> str:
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


def rank_places(
    text: str, places: list[PlaceCandidate], config: ResolveConfig
) -> list[RankedPlace]:
    """Places matching every spoken word first, then by name, city, house number, the bare
    name of a city, in-area and words matched as said.

    Remaining ties keep the search order.

    The raw title can be garbled, so a place without an address label is dropped.
    """
    words, numbers = _query_words(text), number_tokens(text)
    distinctive = {word for word in words if word.distinctive}
    names_home = names_home_city(text)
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
            RankedPlace(
                place=place,
                label=name,
                primary=len(in_name),
                secondary=len(in_rest),
                number_match=len(numbers & name_numbers),
                from_center_m=from_center,
                in_area=from_center <= config.service_radius_m,
                as_said=len(as_said),
                complete=distinctive <= in_name | in_rest
                and (not names_home or _is_in_home_city(place)),
                has_numbers=numbers <= name_numbers,
                is_named_city=place.place_type == CITY and _is_whole_query(text, name),
            )
        )
    return sorted(ranked, key=lambda r: (*r.score, r.in_area, r.as_said), reverse=True)


def is_apart(a: RankedPlace, b: RankedPlace) -> bool:
    return haversine_m(a.place.lat, a.place.lon, b.place.lat, b.place.lon) > SAME_PLACE_M


def names_home_city(text: str) -> bool:
    return HOME_CITY in normalize_text(text)
