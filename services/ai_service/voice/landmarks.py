"""Known Tel Aviv landmarks with fuzzy Hebrew/English matching.

A landmark is answered without a search and without a question, so every word that was said must
belong to it: "עזריאלי חולון" is another mall and "רחוב גורדון" is a street, not the beach.
frontend/src/lib/voiceCommand.ts follows the same rules. matcher_cases.json is the table both are
tested against; change them together.
"""

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Landmark:
    """A known place in Tel Aviv: id, name, position and the other names it may be called."""

    id: str
    name: str
    lat: float
    lon: float
    aliases: tuple[str, ...]


def _load() -> tuple[Landmark, ...]:
    """Read the landmarks from landmarks.json."""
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
    """Normalize text for matching: unify the Unicode form, remove niqqud, quotes and punctuation,
    lower-case and collapse spaces.
    """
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
    # "לכיכר" is pronounced "le-khikar" and transcribed as "לחיכר"; "חיכר" is not a word.
    if stripped == "חכר":
        return "ככר"
    return stripped or token


def number_tokens(text: str) -> set[str]:
    """The numbers (such as house numbers) in a text."""
    return {token for token in normalize_text(text).split() if _NUMBER.fullmatch(token)}


def _tokens(text: str) -> tuple[str, ...]:
    """The words of an already normalized text, each reduced to its consonant skeleton."""
    return tuple(skeleton(t) for t in text.split())


# Words that name a kind of street, not a place: sharing one says nothing about a match.
GENERIC_WORDS = frozenset(
    (
        *("רחוב", "שדרות", "כיכר", "ככר", "דרך", "סמטה", "סמטת", "שכונת"),
        *("street", "st", "square", "road", "avenue", "boulevard"),
    )
)
# Words around a destination that say nothing about which place it is.
_FILLER_WORDS = frozenset(
    (
        *("חניה", "חנייה", "חניון", "חניות", "חניונים", "לחנות", "ליד", "בקרבת", "באזור"),
        *("תמצא", "תמצאי", "מצא", "מצאי", "לי", "לנו", "אני", "רוצה", "צריך", "צריכה"),
        *("חפש", "תחפש", "תחפשי", "לחפש", "בבקשה", "את", "איזה", "משהו", "אפשר", "תראה", "הראה"),
        *("של", "על", "יד", "מול", "סמוך", "בסמוך"),
        *("parking", "park", "lot", "lots", "garage", "spot", "near", "around", "by", "in", "at"),
        *("next", "close", "find", "me", "a", "an", "the", "search", "for", "please", "i", "need"),
        *("want", "show", "to", "some", "of", "on"),
    )
)
# "I'm driving to ...". "בדרך" is not here, because it is also "on the road": see _filler_positions.
_DRIVING_WORDS = frozenset(
    (
        *("נוסע", "נוסעת", "נוסעים", "נוסעות", "ניסע", "הולך", "הולכת", "הולכים", "הולכות", "נלך"),
        *("קח", "קחי", "תקח", "תיקח", "תקחי", "תיקחי", "אותי", "אותנו", "בוא", "בואי", "בואו"),
        "אנחנו",
    )
)
# With the house number of the landmark these add nothing: "רחוב הברזל 20". Without it they name
# the street.
_STREET_WORDS = frozenset(("רחוב", "street", "st"))
# Kinds of place that people add to a landmark although its name does not have them.
_FITTING_KINDS: dict[str, tuple[str, ...]] = {
    "azrieli": ("קניון", "הקניון", "מגדל", "מגדלי", "mall", "tower", "towers"),
    "habima": ("כיכר", "ככר", "square"),
    "hatachana": ("מתחם",),
    "ichilov": ("החולים",),
    "ramat-aviv-mall": ("הקניון",),
    "sarona": ("מתחם", "שוק", "מרקט", "market"),
}
# The only parts of a name that stand for the whole landmark. Any other part goes to place search:
# "בגין" is usually the road and not the park, and "יפו" is not only its port.
_SHORT_NAMES: dict[str, tuple[str, ...]] = {
    "dizengoff": ("דיזנגוף", "dizengoff"),
    "habima": ("הבימה",),
    "carmel": ("הכרמל",),
    "expo-tel-aviv": ("אקספו", "expo"),
    "blumfield": ("bloomfield",),
}
# In normalized text, where ת"א is "תא" and a Hebrew hyphen joins the words around it.
_HOME_CITY = re.compile(r"תל ?אביב( ?יפו)?\b|\b[במל]?תא\b|\btel ?aviv( (yafo|jaffa))?\b")


def home_city_positions(tokens: list[str]) -> set[int]:
    """Which of the normalized words say Tel Aviv, with any attached prefix letter."""
    said, positions, start = list(_HOME_CITY.finditer(" ".join(tokens))), set(), 0
    for i, token in enumerate(tokens):
        end = start + len(token)
        if any(start < m.end() and end > m.start() for m in said):
            positions.add(i)
        start = end + 1
    return positions


_LABELS: tuple[tuple[Landmark, tuple[str, ...]], ...] = tuple(
    (lm, _tokens(normalize_text(label)))
    for lm in LANDMARKS
    for label in (lm.name, *lm.aliases, *_SHORT_NAMES.get(lm.id, ()))
)
# Beside a label of the landmark these add nothing new: "איכילוב בית חולים", "קניון עזריאלי".
_OWN_WORDS: dict[str, frozenset[str]] = {
    lm.id: frozenset(
        (
            *(token for other, label in _LABELS if other.id == lm.id for token in label),
            *(skeleton(word) for word in _FITTING_KINDS.get(lm.id, ())),
        )
    )
    for lm in LANDMARKS
}


def _names(lm: Landmark, label: tuple[str, ...], words: list[str], neutral: set[int]) -> bool:
    """The label is in the words, and every other word is neutral or belongs to the landmark."""
    tokens, n = _tokens(" ".join(words)), len(label)
    own = _OWN_WORDS[lm.id]
    if any(token in own and _NUMBER.fullmatch(token) for token in tokens):
        neutral = neutral | {j for j, word in enumerate(words) if word in _STREET_WORDS}
    return any(
        tokens[i : i + n] == label
        and all(i <= j < i + n or j in neutral or token in own for j, token in enumerate(tokens))
        for i in range(len(tokens) - n + 1)
    )


def _is_on_the_way(words: list[str], i: int) -> bool:
    """ "בדרך לשרונה" is on the way to Sarona, but "בדרך יפו" is a road."""
    return words[i] == "בדרך" and i + 1 < len(words) and words[i + 1].startswith("ל")


def _filler_positions(words: list[str]) -> set[int]:
    """The positions of the words that say nothing about the place (filler, driving words and "on
    the way to").
    """
    return {
        i
        for i, word in enumerate(words)
        if word in _FILLER_WORDS or word in _DRIVING_WORDS or _is_on_the_way(words, i)
    }


def _variants(text: str) -> list[list[str]]:
    """The words as said and without filler, each also without a letter attached to the first."""
    said = normalize_text(text).split()
    filler = _filler_positions(said)
    variants = [said, [word for i, word in enumerate(said) if i not in filler]]
    # "אני נוסע משרונה" says where the drive starts.
    is_driving = any(
        word in _DRIVING_WORDS or _is_on_the_way(said, i) for i, word in enumerate(said)
    )
    attached = "בל" if is_driving else "בלמ"
    for words in variants[:]:
        if words and len(words[0]) > 3 and words[0][0] in attached:
            variants.append([words[0][1:], *words[1:]])
    return [words for words in variants if words]


def match_landmark(text: str) -> Landmark | None:
    """The single landmark the text names, or None when absent, ambiguous or something else."""
    variants = _variants(text)
    # The text as said comes first: "park" is filler, and also part of "Menachem Begin Park".
    for words in variants:
        tokens = _tokens(" ".join(words))
        exact = {lm.id: lm for lm, label in _LABELS if label == tokens}
        if exact:
            return next(iter(exact.values())) if len(exact) == 1 else None
    for words in variants:
        neutral = home_city_positions(words) | _filler_positions(words)
        named = {lm.id: lm for lm, label in _LABELS if _names(lm, label, words, neutral)}
        if named:
            return next(iter(named.values())) if len(named) == 1 else None
    return None


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in metres between two latitude and longitude points (haversine formula)."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_landmark(lat: float, lon: float, max_m: float) -> tuple[Landmark, float] | None:
    """The landmark nearest to a point and its distance, if one is within `max_m` metres; otherwise
    None.
    """
    best: tuple[Landmark, float] | None = None
    for lm in LANDMARKS:
        d = haversine_m(lat, lon, lm.lat, lm.lon)
        if d <= max_m and (best is None or d < best[1]):
            best = (lm, d)
    return best
