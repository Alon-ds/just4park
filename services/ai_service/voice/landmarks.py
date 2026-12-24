"""Known Tel Aviv landmarks with fuzzy Hebrew/English matching.

Port of the matching rules in frontend/src/lib/voiceCommand.ts.
"""

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Landmark:
    id: str
    name: str
    lat: float
    lon: float
    aliases: tuple[str, ...]


def _load() -> tuple[Landmark, ...]:
    raw = json.loads((Path(__file__).with_name("landmarks.json")).read_text("utf-8"))
    return tuple(Landmark(e["id"], e["name"], e["lat"], e["lon"], tuple(e["aliases"])) for e in raw)


LANDMARKS: tuple[Landmark, ...] = _load()

_NIQQUD = re.compile("[\u0591-\u05c7]")
_QUOTES = re.compile("[\u05f3\u05f4'\u2019\"\u201c\u201d]")
_PUNCT = re.compile(r"[^\w\s]|_")
_HEBREW = re.compile("[\u05d0-\u05ea]")
# House numbers may carry an entrance letter: "12א", "5b".
_NUMBER = re.compile(r"\d+[א-תa-z]?")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = _NIQQUD.sub("", text)
    text = _QUOTES.sub("", text)
    text = _PUNCT.sub(" ", text).lower()
    return " ".join(text.split())


def skeleton(token: str) -> str:
    """Drop the vowel letters י and ו from Hebrew tokens so spelling variants meet."""
    if not _HEBREW.search(token):
        return token
    stripped = token.replace("י", "").replace("ו", "")
    return stripped or token


def number_tokens(text: str) -> set[str]:
    return {token for token in normalize_text(text).split() if _NUMBER.fullmatch(token)}


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(skeleton(t) for t in text.split())


# Words that name a kind of street, not a place: sharing one says nothing about a match.
GENERIC_WORDS = frozenset(
    (
        *("רחוב", "שדרות", "כיכר", "ככר", "דרך", "סמטה", "סמטת", "שכונת"),
        *("street", "st", "square", "road", "avenue", "boulevard"),
    )
)
# Kinds of place in the landmark names: alone they name no landmark ("קניון" is not one mall).
# Kept apart because place search does rank by them: "קניון X" is the mall, not the street X.
_PLACE_KINDS = frozenset(
    (
        *("מרכז", "מסחרי", "שוק", "קניון", "פארק", "חוף", "נמל", "בית", "חולים", "תיאטרון"),
        *("אצטדיון", "היכל", "אוניברסיטת", "center", "market", "mall", "park", "beach", "port"),
        *("hospital", "theater", "stadium", "arena", "university", "station", "the"),
    )
)
_NAMELESS = frozenset(skeleton(word) for word in GENERIC_WORDS | _PLACE_KINDS)

# "התחנה" is also the first word of other places (the central bus station), so inside a longer
# sentence it counts only next to these words.
_COMMON_NOUN_LABEL = _tokens("התחנה")
_COMMON_NOUN_COMPANY = frozenset(_tokens("מתחם תל אביב יפו"))

_LABELS: tuple[tuple[Landmark, tuple[str, ...]], ...] = tuple(
    (lm, _tokens(normalize_text(label))) for lm in LANDMARKS for label in (lm.name, *lm.aliases)
)
_NUMBERS_BY_ID: dict[str, set[str]] = {
    lm.id: number_tokens(" ".join((lm.name, *lm.aliases))) for lm in LANDMARKS
}


def _contains(hay: tuple[str, ...], needle: tuple[str, ...]) -> bool:
    n = len(needle)
    return n > 0 and any(hay[i : i + n] == needle for i in range(len(hay) - n + 1))


def _names(tokens: tuple[str, ...], label: tuple[str, ...]) -> bool:
    if not _contains(tokens, label):
        return False
    return label != _COMMON_NOUN_LABEL or _COMMON_NOUN_COMPANY.issuperset(set(tokens) - set(label))


def _unique(items: list[tuple[Landmark, tuple[str, ...]]]) -> list[Landmark]:
    return list({lm.id: lm for lm, _ in items}.values())


def _match_one(dest: str) -> Landmark | None:
    tokens = _tokens(dest)
    if not tokens:
        return None
    # "גורדון 12" is an address on Gordon Street, not Gordon Beach.
    numbers = number_tokens(dest)
    labels = [x for x in _LABELS if numbers <= _NUMBERS_BY_ID[x[0].id]]
    exact = _unique([x for x in labels if x[1] == tokens])
    if exact:
        return exact[0] if len(exact) == 1 else None
    contained = [x for x in labels if _names(tokens, x[1])]
    if contained:
        longest = max(len(t) for _, t in contained)
        found = _unique([x for x in contained if len(x[1]) == longest])
        return found[0] if len(found) == 1 else None
    if len(dest) >= 3 and not _NAMELESS.issuperset(tokens):
        partial = _unique([x for x in labels if _contains(x[1], tokens)])
        if len(partial) == 1:
            return partial[0]
    return None


def match_landmark(text: str) -> Landmark | None:
    """The single landmark the text names, or None when absent or ambiguous."""
    dest = normalize_text(text)
    direct = _match_one(dest)
    if direct is not None:
        return direct
    parts = dest.split(" ")
    if parts[0] and parts[0][0] in "בלמ" and len(parts[0]) > 3:
        return _match_one(" ".join([parts[0][1:], *parts[1:]]))
    return None


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_landmark(lat: float, lon: float, max_m: float) -> tuple[Landmark, float] | None:
    best: tuple[Landmark, float] | None = None
    for lm in LANDMARKS:
        d = haversine_m(lat, lon, lm.lat, lm.lon)
        if d <= max_m and (best is None or d < best[1]):
            best = (lm, d)
    return best
