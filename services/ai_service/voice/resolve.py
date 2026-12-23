"""Turn a spoken destination into search coordinates.

Known landmarks win without any network call. Everything else goes through place search,
is re-ranked against what was said, checked against the service area and, when close enough,
snapped to a landmark (exact addresses and places found by name never are). The spoken text is personal data: nothing
here prints or stores it.
"""

import re
from typing import Literal

from pydantic import BaseModel

from services.ai_service.voice.landmarks import (
    match_landmark,
    nearest_landmark,
    normalize_text,
    number_tokens,
)
from services.ai_service.voice.place_ranking import (
    PRECISE_PLACE_TYPES,
    Confidence,
    RankedPlace,
    ResolveConfig,
    is_apart,
    label_with_city,
    names_home_city,
    rank_places,
)
from services.ai_service.voice.places_client import PlaceSearcher

__all__ = ["Resolution", "ResolveConfig", "ResolvedCandidate", "resolve_destination"]

MAX_CANDIDATES = 3
# As Amazon spells it. The short name is also its administrative district, so searching with it
# returns places in Herzliya or Givatayim and can miss the city altogether.
HOME_CITY_OFFICIAL = "תל אביב - יפו"
# Amazon's Hebrew search finds "פלורנטין" but not "רחוב פלורנטין".
_STREET_WORD = re.compile(r"\b[בלמהוש]?רחוב\b")
_HOME_CITY_SAID = re.compile(r"תל[\s-]+אביב(\s*-?\s*יפו)?")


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


def _most_central(
    best: RankedPlace, others: list[RankedPlace], config: ResolveConfig
) -> RankedPlace | None:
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
        and is_apart(best, other)
    ]
    if not rivals:
        return None
    return min(
        (best, *rivals),
        key=lambda r: r.from_center_m,
    )


def _same_name_elsewhere(best: RankedPlace, others: list[RankedPlace]) -> list[ResolvedCandidate]:
    """The places to choose from when the named city has the same name twice, far apart.

    A better score settles it: "Herzl 5 Tel Aviv" names the city, so Ramat Gan is no rival.
    """

    def is_rival(other: RankedPlace) -> bool:
        same_score = (other.score, other.as_said) == (best.score, best.as_said)
        return same_score and other.label_key == best.label_key

    # The search can return one address twice; an identical full label is the same place.
    by_address: dict[str, RankedPlace] = {best.place.label: best}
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
            label=label_with_city(r.place.label),
            latitude=r.place.lat,
            longitude=r.place.lon,
        )
        for r in distinct[:MAX_CANDIDATES]
    ]


def _home_city_queries(text: str) -> list[str]:
    """What to search, in order, when the text as said did not find the place in the home city."""
    words = _STREET_WORD.sub("", text).split()
    if not names_home_city(text):
        return [" ".join((*words, HOME_CITY_OFFICIAL))]
    # The number may be what is missing there: its street beats the number in another city.
    street = [word for word in words if not number_tokens(word)]
    queries = [_HOME_CITY_SAID.sub(HOME_CITY_OFFICIAL, " ".join(w)) for w in (words, street)]
    said = normalize_text(text)
    return [query for query in dict.fromkeys(queries) if normalize_text(query) != said]


def _may_be_missing_from_home_city(text: str, ranked: list[RankedPlace]) -> bool:
    """Whether the search may have overlooked the home city.

    It sometimes returns only a same-named street in another city, or something unrelated.
    """
    best = ranked[0]
    if best.is_named_city or any(r.full_match and r.in_home_city for r in ranked):
        return False
    if names_home_city(text):
        return True
    if best.primary > 0 and best.secondary > 0:  # another city was named
        return False
    return not best.full_match or best.place.place_type in PRECISE_PLACE_TYPES


async def _search(text: str, searcher: PlaceSearcher, config: ResolveConfig) -> list[RankedPlace]:
    """Ranked places; searching again in the home city counts only when it matches fully.

    Its home results then lead, and the rest stay so that same-named places are still noticed.
    """
    center = config.center_lat, config.center_lon
    ranked = rank_places(text, await searcher.search(text, *center), config)
    if not ranked or not _may_be_missing_from_home_city(text, ranked):
        return ranked
    names_home = names_home_city(text)
    for query in _home_city_queries(text):
        found = rank_places(text, await searcher.search(query, *center), config)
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
    if names_home_city(text) and not best.in_home_city:
        label = label_with_city(best.place.label)
    central = _most_central(best, others, config)
    if central is not None:
        # A guess, however exact the address: low makes every client ask before searching.
        best, confidence = central, "low"
        label = label_with_city(best.place.label)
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
