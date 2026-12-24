"""Turn a spoken destination into search coordinates.

Known landmarks win without any network call. Everything else goes through place search,
is re-ranked against what was said, checked against the service area and, when close enough,
snapped to a landmark (exact addresses, places found by name and partial matches never are). The spoken text is
personal data: nothing here prints or stores it.
"""

import asyncio
import re
from typing import Literal

from pydantic import BaseModel, PrivateAttr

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
from services.ai_service.voice.places_client import PlaceSearcher, PlaceSearchError

__all__ = ["Resolution", "ResolveConfig", "ResolvedCandidate", "resolve_destination"]

MAX_CANDIDATES = 3
# For all repeat searches together (about 0.6 s each). The caller limits the whole request, so a
# slow repeat must stop early enough to leave the first answer.
REPEAT_SEARCH_TIMEOUT_S = 3.0
# As Amazon spells it. The short name is also its administrative district, so searching with it
# returns places in Herzliya or Givatayim and can miss the city altogether.
HOME_CITY_OFFICIAL = "תל אביב - יפו"
# Amazon's Hebrew search finds "פלורנטין" but not "רחוב פלורנטין".
_STREET_WORD = re.compile(r"\b[בלמהוש]?רחוב\b")
_HOME_CITY_SAID = re.compile(
    r"תל[\s־-]*אביב([\s־-]*יפו)?\b|\btel[\s-]*aviv([\s-]*(yafo|jaffa))?\b"
    # ת"א and תא, alone or after an attached prefix letter.
    r"|(?:(?<!\w)|(?<=\b[במל]))ת[\"'״׳“”’]{0,2}א(?!\w)",
    re.IGNORECASE,
)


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
    _provisional: bool = PrivateAttr(default=False)

    @property
    def is_provisional(self) -> bool:
        """A repeat search failed, so asking again may give a better answer: do not cache it."""
        return self._provisional


def _is_same_name(a: RankedPlace, b: RankedPlace) -> bool:
    """Whether both answer to what was said, so that only the city tells them apart.

    One city may write the name in full: "י. ל. גורדון 12" is "גורדון 12" elsewhere. A business
    named after a street is not that street.
    """
    if a.name_key == b.name_key:
        return True
    return (
        (a.full_match and b.full_match)
        and (a.primary, a.number_match) == (b.primary, b.number_match)
        and a.is_named_place == b.is_named_place
        and a.city != b.city
    )


def _most_central(text: str, best: RankedPlace, others: list[RankedPlace]) -> RankedPlace | None:
    """When no city was named and the name exists in several, the one nearest the center.

    None when there is nothing to choose from.
    """
    if best.primary == 0 or best.secondary > 0 or best.is_named_city:
        return None
    if names_home_city(text) and best.in_home_city:
        return None
    rivals = [
        other
        for other in others
        if _is_same_name(best, other)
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


async def _search_home_city(
    text: str, ranked: list[RankedPlace], searcher: PlaceSearcher, config: ResolveConfig
) -> list[RankedPlace]:
    """The places with full matches in the home city first, or as they were when it has none.

    The rest stay so that same-named places are still noticed.
    """
    for query in _home_city_queries(text):
        places = await searcher.search(query, config.center_lat, config.center_lon)
        found = rank_places(text, places, config)
        at_home = [r for r in found if r.full_match and r.in_home_city]
        if at_home and (names_home_city(text) or at_home[0].number_match >= ranked[0].number_match):
            return [*at_home, *(r for r in (*found, *ranked) if r not in at_home)]
    return ranked


async def _search(
    text: str, searcher: PlaceSearcher, config: ResolveConfig
) -> tuple[list[RankedPlace], bool]:
    """Ranked places, and whether every search that was needed has answered.

    The repeats are there to improve the first answer, so their failure is not the request's. The
    exception is an answer out of the area: Tel Aviv was not checked, and trying again may find it.
    """
    places = await searcher.search(text, config.center_lat, config.center_lon)
    ranked = rank_places(text, places, config)
    if not ranked or not _may_be_missing_from_home_city(text, ranked):
        return ranked, True
    try:
        async with asyncio.timeout(REPEAT_SEARCH_TIMEOUT_S):
            return await _search_home_city(text, ranked, searcher, config), True
    except (PlaceSearchError, TimeoutError):
        if not ranked[0].in_area:
            raise PlaceSearchError("repeat place search failed") from None
        return ranked, False


async def resolve_destination(
    text: str, searcher: PlaceSearcher, config: ResolveConfig
) -> Resolution:
    """Resolve what was said to one place.

    `PlaceSearchError` propagates to the caller only when there is no usable answer.
    """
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

    ranked, all_answered = await _search(text, searcher, config)
    result = _choose(text, ranked, config, is_guess=not all_answered)
    result._provisional = not all_answered
    return result


def _choose(
    text: str, ranked: list[RankedPlace], config: ResolveConfig, is_guess: bool
) -> Resolution:
    """The answer for ranked places. A guess is always low, so every client asks before searching."""
    if not ranked:
        return Resolution(status="not_found", confidence="low")

    best, *others = ranked
    confidence: Confidence = "low" if is_guess else best.confidence
    if not best.in_area:
        return Resolution(status="out_of_area", label=best.label, confidence=confidence)

    others = [r for r in others if r.in_area]
    central = _most_central(text, best, others)
    if central is not None:
        best, confidence = central, "low"
    elif choices := _same_name_elsewhere(best, others):
        return Resolution(
            status="ambiguous", label=best.label, confidence="low", candidates=choices
        )

    # Found by only part of what was said ("כיכר רבין ירושלים"): the question must say what and
    # where it is, and the name of a landmark would hide that.
    partly_found = best.primary > 0 and not best.complete
    nearby = (
        None
        if best.is_exact_place or partly_found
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
        # The client asks about a low answer, so its label must say which city.
        label=label_with_city(best.place.label) if confidence == "low" else best.label,
        latitude=best.place.lat,
        longitude=best.place.lon,
        source="geocoded",
        confidence=confidence,
    )
