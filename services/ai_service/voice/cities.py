"""Which city a driver named, other than Tel Aviv (see landmarks.home_city_positions).

Used only to notice that a result lies in another city than the one that was said, so a name that is
missing here only means that no question is asked. The towns of the 25 km service area are all meant
to be here, and the larger cities beyond it. Left out on purpose: שדרות, which is also the word for
boulevard, and names that are mostly people or common words (אריאל, עומר, טירה).
"""

from collections.abc import Collection

from services.ai_service.voice.landmarks import normalize_text, skeleton

# One line per city: the usual name, then short, English and other spellings.
_CITIES = """
רמת גן, ר"ג, Ramat Gan
גבעתיים, Givatayim
חולון, Holon
בת ים, Bat Yam
בני ברק, ב"ב, Bnei Brak
פתח תקווה, פ"ת, Petah Tikva, Petach Tikva
ראשון לציון, ראשל"צ, Rishon LeZion, Rishon Lezion
הרצליה, Herzliya
רמת השרון, Ramat HaSharon
הוד השרון, Hod HaSharon
כפר סבא, כ"ס, Kfar Saba, Kefar Sava
רעננה, Raanana, Ra'anana
אור יהודה, Or Yehuda
יהוד, Yehud
קרית אונו, Kiryat Ono, Qiryat Ono
גבעת שמואל, Givat Shmuel
אזור
רחובות, Rehovot
נס ציונה, Ness Ziona, Nes Tsiyona
לוד, Lod
רמלה, Ramla
ראש העין, Rosh HaAyin
שוהם, Shoham
גני תקווה, Ganei Tikva, Gane Tikva
סביון, Savyon
כפר שמריהו, Kfar Shmaryahu, Kefar Shemaryahu
רשפון, Rishpon
אלעד, Elad
בית דגן, Beit Dagan, Bet Dagan
באר יעקב, Beer Yaakov, Be'er Ya'akov
כפר חב"ד, Kfar Chabad, Kfar Habad
קרית עקרון, Kiryat Ekron
מזכרת בתיה, Mazkeret Batya
גדרה, Gedera
אבן יהודה, Even Yehuda
תל מונד, Tel Mond
קדימה צורן, Kadima Zoran
כוכב יאיר, Kochav Yair, Kokhav Yair
כפר קאסם, כפר קסם, Kafr Qasim, Kfar Kassem
ג'לג'וליה, Jaljulia
טייבה, Tayibe, Taibe
מודיעין, Modiin, Modi'in
יבנה, Yavne
אשדוד, Ashdod
אשקלון, Ashkelon
נתניה, Netanya
חדרה, Hadera
ירושלים, Jerusalem
בית שמש, Beit Shemesh
חיפה, Haifa
באר שבע, ב"ש, Beer Sheva, Be'er Sheva, Beersheba
אילת, Eilat
עכו, Acre, Akko
נהריה, Nahariya
כרמיאל, Karmiel
טבריה, Tiberias
צפת, Safed, Tzfat
עפולה, Afula
נצרת, Nazareth
קרית גת, Kiryat Gat
קרית שמונה, Kiryat Shmona
קרית ביאליק, Kiryat Bialik
קרית מוצקין, Kiryat Motzkin
קרית אתא, Kiryat Ata
דימונה, Dimona
ערד, Arad
"""
# The town of Azor is written like "area": "אזור אבן גבירול" is the area around that street. Only
# the last word, without a prefix, is the town: "הרצל 5 אזור".
_AREA = "אזור"
_NEAR_PREFIXES = "בל"  # in, to
# Shorter than this, a word is not taken apart: "ברג" is a name, not "in ר"ג".
_MIN_LEN = 3

Words = tuple[str, ...]
CITIES: tuple[tuple[Words, ...], ...] = tuple(
    tuple(tuple(normalize_text(name).split()) for name in line.split(","))
    for line in _CITIES.strip().splitlines()
)


def _same(a: str, b: str) -> bool:
    """Equal, give or take one vowel letter: "קריית" is "קרית", but "רחבת" is not "רחובות"."""
    key = skeleton(b)
    is_variant = len(key) >= _MIN_LEN and abs(len(a) - len(b)) <= 1 and skeleton(a) == key
    return a == b or is_variant


def count_name(words: Words, name: Words, *, with_prefix: bool) -> int:
    """How often the name appears in the words, optionally as "in ..." or "to ..."."""

    def is_at(i: int) -> bool:
        first, *rest = words[i : i + len(name)]
        has_prefix = with_prefix and len(first) > _MIN_LEN and first[0] in _NEAR_PREFIXES
        stripped = first[1:] if has_prefix else first
        return (_same(first, name[0]) or _same(stripped, name[0])) and all(
            _same(a, b) for a, b in zip(rest, name[1:], strict=True)
        )

    return sum(is_at(i) for i in range(len(words) - len(name) + 1))


def _without_area_words(words: Words) -> Words:
    def is_area(i: int) -> bool:
        word = words[i]
        has_prefix = word[0] in _NEAR_PREFIXES and _same(word[1:], _AREA)
        return has_prefix or (_same(word, _AREA) and i < len(words) - 1)

    return tuple(word for i, word in enumerate(words) if not is_area(i))


def named_cities(text: str, name: str, also: Collection[str] = ()) -> list[tuple[Words, ...]]:
    """The cities said in the text, each with all its spellings.

    `name` is the part of the found place's own name that already explains what was said: in "רחוב
    ירושלים" the city is the name of the street. `also` holds normalized city names from the results.
    """
    words = _without_area_words(tuple(normalize_text(text).split()))
    explained = tuple(normalize_text(name).split())
    extra = tuple((tuple(city.split()),) for city in also if city)
    found = []
    for spellings, with_prefix in (*((c, True) for c in CITIES), *((c, False) for c in extra)):
        said = max(count_name(words, s, with_prefix=with_prefix) for s in spellings)
        in_name = max(count_name(explained, s, with_prefix=with_prefix) for s in spellings)
        if said > in_name:
            found.append(spellings)
    return found
