"""Read the addresses that place search returns and rank them against what was said.

The spoken text is personal data: nothing here prints or stores it.
"""

import re
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Literal

from services.ai_service.voice.cities import count_name, named_cities
from services.ai_service.voice.landmarks import (
    GENERIC_WORDS,
    haversine_m,
    home_city_positions,
    normalize_text,
    number_tokens,
    skeleton,
)
from services.ai_service.voice.places_client import PlaceCandidate

Confidence = Literal["high", "medium", "low"]

MIN_WORD_LEN = 2
MIN_FUZZY_STRIPPED_LEN = 4
SAME_PLACE_M = 400
EXACT_ADDRESS = "PointAddress"
CITY = "Locality"
NAMED_PLACE_TYPES = frozenset({"PointOfInterest", "District"})
PRECISE_PLACE_TYPES = frozenset({EXACT_ADDRESS, "Street"})
COUNTRIES = frozenset({"ישראל", "israel"})
# The short name is also Amazon's administrative district.
HOME_CITY_NAMES = frozenset({"תל אביב", "tel aviv"})
# Short words that name no place. Any other short word counts: "בת ים" is made of two.
FILLER_WORDS = frozenset(
    (*("שד", "רח", "מס", "דר", "של", "על", "את", "לי"), *("in", "at", "on", "of", "to", "rd"))
)
ATTACHED_PREFIXES = "בלמהוש"
_POSTAL_CODE = re.compile(r"\b\d{5,7}\b")


@dataclass(frozen=True)
class ResolveConfig:
    """The settings of the place lookup: the snap radius to a landmark, the centre of the service
    area and its radius.
    """

    snap_radius_m: int
    center_lat: float
    center_lon: float
    service_radius_m: int


@dataclass(frozen=True)
class RankedPlace:
    """A place found by the search, with how well it matches the spoken text: words matched in its
    name and in the rest of the address, house number matches, distance from the centre, and
    whether it is in the service area.
    """

    place: PlaceCandidate
    label: str
    primary: int  # query words found in the place name (before the first comma)
    secondary: int  # words found in the rest of the address (the city), beyond those in the name
    number_match: int  # house numbers in the name; a tie-break, never evidence on its own
    from_center_m: float
    in_area: bool
    as_said: int  # matches that did not need a prefix letter removed; the last tie-break
    # Every word that names something is in the address, and Tel Aviv, if said, is its city.
    complete: bool
    has_numbers: bool  # every spoken house number is in the name
    is_same_building: bool  # ... or is, apart from the entrance letter: "12א" at "12"
    is_named_city: bool  # a city, and its name is all that was said
    city_was_said: bool  # the city of this place, and not only a name that resembles it

    @property
    def full_match(self) -> bool:
        """True when every word that names something is in the address and the name itself matches."""
        return self.complete and self.primary > 0

    @property
    def score(self) -> tuple[bool, int, int, int, bool]:
        """The sort key of the match: a full match first, then the words matched in the name and in
        the address, then the house numbers, then whether it is the named city.
        """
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
        """True when the place is in Tel Aviv."""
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
    def city(self) -> str:
        """The city of the place, taken from its address."""
        return _city(self.place)

    @property
    def is_named_place(self) -> bool:
        """True when the place is a named place type (such as a venue) and not only an address."""
        return self.place.place_type in NAMED_PLACE_TYPES

    @property
    def label_key(self) -> tuple[str, ...]:
        """The words of the place's label, as skeletons, used to recognize the same place."""
        return tuple(skeleton(t) for t in normalize_text(self.label).split())

    @property
    def name_key(self) -> tuple[str, ...]:
        """The label without its street word: "שדרות רוטשילד 10" is also "רוטשילד 10"."""
        tokens = normalize_text(self.label).split()
        return tuple(skeleton(t) for t in tokens if t not in GENERIC_WORDS)

    @property
    def confidence(self) -> Confidence:
        """How sure the match is: low when the name does not match, a word is missing, the place is
        in another city than the one said, or the house number is missing; high for a precise
        place with its number; otherwise medium.
        """
        # Nobody asked for another city than Tel Aviv, so being there is a guess.
        elsewhere_unasked = not self.in_home_city and not self.city_was_said
        # A street can be far from a house number that was not found on it, so that is a guess too.
        number_missing = not self.has_numbers and not self.is_same_building
        if self.primary == 0 or not self.complete or elsewhere_unasked or number_missing:
            return "low"
        precise = self.place.place_type in PRECISE_PLACE_TYPES and self.has_numbers
        return "high" if precise else "medium"


def _address_parts(address: str) -> tuple[str, list[str]]:
    """The place name, and the rest up to the city, without postal code, district and country.

    "גורדון, הרצליה, תל אביב, ישראל" is in Herzliya: a bare "תל אביב" after a city is the
    administrative district.
    """
    name, *rest = (part.strip() for part in address.split(","))
    if rest and normalize_text(rest[-1]) in COUNTRIES:
        rest.pop()
    rest = [part for part in (_POSTAL_CODE.sub("", part).strip() for part in rest) if part]
    if len(rest) > 1 and normalize_text(rest[-1]) in HOME_CITY_NAMES:
        rest.pop()
    return name, rest


def _city(place: PlaceCandidate) -> str:
    """The city part of a place's address (for a city itself, its own name)."""
    name, rest = _address_parts(place.label)
    if place.place_type == CITY:  # what follows is its region: "אילת, דרום"
        return normalize_text(name)
    return normalize_text(rest[-1]) if rest else ""


def _is_in_home_city(place: PlaceCandidate) -> bool:
    """True when the city of the place is Tel Aviv."""
    return 0 in home_city_positions(_city(place).split())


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
        """True when the word helps to tell places apart (it is not a filler word)."""
        return self.as_said not in FILLER_WORDS

    def is_as_said_in(self, tokens: AbstractSet[str]) -> bool:
        """True when the word as it was said is among the tokens (compared by skeleton)."""
        return skeleton(self.as_said) in {skeleton(token) for token in tokens}

    def is_in(self, tokens: AbstractSet[str]) -> bool:
        """True when the word is among the tokens, as said or without its prefix letter. A short
        remainder is compared as written.
        """
        if self.is_as_said_in(tokens):
            return True
        if self.stripped is None:
            return False
        # A short remainder is compared literally: by skeleton "בגין" would become "גן".
        if len(self.stripped) < MIN_FUZZY_STRIPPED_LEN:
            return self.stripped in tokens
        return skeleton(self.stripped) in {skeleton(token) for token in tokens}


def _query_words(text: str) -> list[_Word]:
    """Every word worth looking for, as often as it was said."""
    words, numbers = [], number_tokens(text)
    for token in normalize_text(text).split():
        if len(token) < MIN_WORD_LEN or token in numbers:
            continue
        has_prefix = token[0] in ATTACHED_PREFIXES and len(token) > MIN_WORD_LEN
        stripped = token[1:] if has_prefix else None
        word = _Word(token, stripped)
        if not word.is_in(GENERIC_WORDS):
            words.append(word)
    return words


def _count_beyond_name(words: list[_Word], name: str, in_rest: AbstractSet[_Word]) -> int:
    """How many words are in the rest of the address and not already used up by the name.

    "בן יהודה" is a street, so it does not name the city of "בן יהודה, אור יהודה" as well.
    A word that was said twice can name both.
    """
    unused, beyond = normalize_text(name).split(), set()
    for word in words:
        used = next((t for t in unused if word.is_as_said_in({t})), None)
        used = used or next((t for t in unused if word.is_in({t})), None)
        if used is not None:
            unused.remove(used)
        elif word in in_rest:
            beyond.add(word)
    return len(beyond)


def _is_city_said(words: list[_Word], place: PlaceCandidate) -> bool:
    """Whether the words name the city of the place, beside or inside its own name.

    Streets are often named after cities, so for them only a word beside the name counts.
    """
    name, _ = _address_parts(place.label)
    city = _city(place).split()
    in_city = {word for word in words if word.is_in(set(city))}
    if _count_beyond_name(words, name, in_city) > 0:
        return True
    is_street = place.place_type not in NAMED_PLACE_TYPES | {CITY}
    return (
        not is_street
        and bool(city)
        and all(any(word.is_in({token}) for word in words) for token in city)
    )


def _home_city_words(text: str) -> set[str]:
    """The words of the text that say Tel Aviv, with any attached prefix letter."""
    tokens = normalize_text(text).split()
    return {tokens[i] for i in home_city_positions(tokens)}


def _without_entrance(numbers: set[str]) -> set[str]:
    """Keep only the digits of the house numbers, so an entrance letter is ignored ("12א" is "12")."""
    return {re.sub(r"\D", "", number) for number in numbers}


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
    said, numbers = _query_words(text), number_tokens(text)
    words = set(said)
    distinctive = {word for word in words if word.distinctive}
    home_city_words = _home_city_words(text)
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
        in_home_city = _is_in_home_city(place)
        if in_home_city:  # said in English, written in Hebrew
            in_rest |= {word for word in words if word.as_said in home_city_words}
        as_said = [word for word in words if word.is_as_said_in(name_tokens | rest_tokens)]
        name_numbers = number_tokens(name)
        from_center = haversine_m(config.center_lat, config.center_lon, place.lat, place.lon)
        ranked.append(
            RankedPlace(
                place=place,
                label=name,
                primary=len(in_name),
                secondary=_count_beyond_name(said, name, in_rest),
                number_match=len(numbers & name_numbers),
                from_center_m=from_center,
                in_area=from_center <= config.service_radius_m,
                as_said=len(as_said),
                complete=distinctive <= in_name | in_rest and (not home_city_words or in_home_city),
                has_numbers=numbers <= name_numbers,
                is_same_building=place.place_type == EXACT_ADDRESS
                and _without_entrance(numbers) <= _without_entrance(name_numbers),
                is_named_city=place.place_type == CITY and _is_whole_query(text, name),
                city_was_said=_is_city_said(said, place),
            )
        )
    return sorted(ranked, key=lambda r: (*r.score, r.in_area, r.as_said), reverse=True)


def is_apart(a: RankedPlace, b: RankedPlace) -> bool:
    """True when two places are far enough from each other to be different places."""
    return haversine_m(a.place.lat, a.place.lon, b.place.lat, b.place.lon) > SAME_PLACE_M


def names_home_city(text: str) -> bool:
    """True when the text names Tel Aviv."""
    return bool(_home_city_words(text))


def contradicts_named_city(text: str, chosen: RankedPlace, ranked: list[RankedPlace]) -> bool:
    """Whether the driver named a city and the chosen place is in another one."""
    city = tuple(chosen.city.split())
    others = {r.city for r in ranked if not r.in_home_city}
    # Only a full match explains a city name as the name of the street: "הרצל ירושלים" does not
    # mean Jerusalem Street.
    named = named_cities(text, chosen.label if chosen.full_match else "", others)
    if any(count_name(city, name, with_prefix=False) for names in named for name in names):
        return False
    if names_home_city(text):
        return not chosen.in_home_city
    return bool(named)
