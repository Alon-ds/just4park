"""Small, deterministic rules corpus for appeals (FR-16: route and deadline checked against the
authority). Every rule the draft cites comes from these files, never from a model."""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from functools import cache
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"


@dataclass(frozen=True)
class Rule:
    """A legal rule or guideline text with its id and title, and the file it comes from (shown to
    the user as the source).
    """

    id: str
    title: str
    text: str
    source: str  # file name, shown to the user as the citation's origin


@dataclass(frozen=True)
class Authority:
    """A supported issuing authority: its key and name, the rule that describes its procedure, and
    the aliases it may be written as.
    """

    key: str
    name: str
    route_rule: str
    aliases: tuple[str, ...]


AUTHORITIES: dict[str, Authority] = {
    a.key: a
    for a in (
        Authority(
            "tel_aviv",
            "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1-\u05d9\u05e4\u05d5",
            "tlv-route",
            (
                "\u05ea\u05dc \u05d0\u05d1\u05d9\u05d1",
                "\u05ea\u05dc-\u05d0\u05d1\u05d9\u05d1",
                '\u05ea"\u05d0',
                "tel aviv",
                "tel-aviv",
                "tlv",
            ),
        ),
        Authority(
            "jerusalem",
            "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05d9\u05e8\u05d5\u05e9\u05dc\u05d9\u05dd",
            "jlm-route",
            ("\u05d9\u05e8\u05d5\u05e9\u05dc\u05d9\u05dd", "jerusalem"),
        ),
        Authority(
            "haifa",
            "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05d7\u05d9\u05e4\u05d4",
            "hfa-route",
            ("\u05d7\u05d9\u05e4\u05d4", "haifa"),
        ),
        Authority(
            "ramat_gan",
            "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05e8\u05de\u05ea \u05d2\u05df",
            "rg-route",
            ("\u05e8\u05de\u05ea \u05d2\u05df", "\u05e8\u05de\u05ea-\u05d2\u05df", "ramat gan"),
        ),
    )
}


@dataclass(frozen=True)
class Ground:
    """A ground for an appeal: its key and label, the rule behind it, the question to ask about the
    facts, a hint about useful evidence, and the keywords that suggest it.
    """

    key: str
    label: str
    rule_id: str
    facts_question: str
    evidence_hint: str
    keywords: tuple[str, ...] = field(default_factory=tuple)


GROUNDS: dict[str, Ground] = {
    g.key: g
    for g in (
        Ground(
            "signage_unclear",
            "\u05d4\u05e9\u05d9\u05dc\u05d5\u05d8 \u05d1\u05de\u05e7\u05d5\u05dd \u05d4\u05d9\u05d4 \u05d7\u05e1\u05e8, \u05de\u05d5\u05e1\u05ea\u05e8 \u05d0\u05d5 \u05dc\u05d0 \u05d1\u05e8\u05d5\u05e8",
            "gen-signage",
            "\u05de\u05d4 \u05d1\u05d3\u05d9\u05d5\u05e7 \u05d4\u05d9\u05d4 \u05dc\u05d0 \u05d1\u05e8\u05d5\u05e8 \u05d1\u05e9\u05d9\u05dc\u05d5\u05d8? (\u05dc\u05de\u05e9\u05dc: \u05d4\u05ea\u05de\u05e8\u05d5\u05e8 \u05d4\u05d9\u05d4 \u05de\u05d5\u05e1\u05ea\u05e8 \u05e2\u05dc \u05d9\u05d3\u05d9 \u05e2\u05e5)",
            "\u05e6\u05d9\u05dc\u05d5\u05dd \u05e9\u05dc \u05d4\u05e9\u05d9\u05dc\u05d5\u05d8 \u05de\u05d4\u05de\u05e7\u05d5\u05dd",
            (
                "\u05e9\u05d9\u05dc\u05d5\u05d8",
                "\u05ea\u05de\u05e8\u05d5\u05e8",
                "\u05e1\u05d9\u05de\u05d5\u05df",
                "\u05d0\u05d3\u05d5\u05dd \u05dc\u05d1\u05df",
                "\u05d0\u05e1\u05d5\u05e8",
            ),
        ),
        Ground(
            "paid",
            "\u05e9\u05d9\u05dc\u05de\u05ea\u05d9 \u05e2\u05d1\u05d5\u05e8 \u05d4\u05d7\u05e0\u05d9\u05d4 \u05d1\u05d6\u05de\u05df \u05d4\u05d3\u05d5\u05d7",
            "gen-payment",
            "\u05d1\u05d0\u05d9\u05d6\u05d5 \u05d3\u05e8\u05da \u05e9\u05d9\u05dc\u05de\u05ea, \u05d5\u05d1\u05d0\u05d9\u05dc\u05d5 \u05e9\u05e2\u05d5\u05ea? (\u05dc\u05de\u05e9\u05dc: \u05d0\u05e4\u05dc\u05d9\u05e7\u05e6\u05d9\u05d9\u05ea \u05e4\u05e0\u05d2\u05d5, 10:05 \u05e2\u05d3 12:00)",
            "\u05d0\u05d9\u05e9\u05d5\u05e8 \u05ea\u05e9\u05dc\u05d5\u05dd \u05de\u05d4\u05d0\u05e4\u05dc\u05d9\u05e7\u05e6\u05d9\u05d4",
            (
                "\u05ea\u05e9\u05dc\u05d5\u05dd",
                "\u05dc\u05d0 \u05e9\u05d5\u05dc\u05dd",
                "\u05d4\u05e1\u05d3\u05e8",
                "\u05db\u05d7\u05d5\u05dc \u05dc\u05d1\u05df",
                "\u05d7\u05e0\u05d9\u05d4 \u05d1\u05ea\u05e9\u05dc\u05d5\u05dd",
            ),
        ),
        Ground(
            "permit",
            "\u05d4\u05d9\u05d4 \u05dc\u05d9 \u05ea\u05d5 \u05d7\u05e0\u05d9\u05d4 \u05d0\u05d6\u05d5\u05e8\u05d9 \u05d0\u05d5 \u05ea\u05d2 \u05e0\u05db\u05d4 \u05d1\u05ea\u05d5\u05e7\u05e3",
            "gen-permit",
            "\u05d0\u05d9\u05d6\u05d4 \u05ea\u05d5 \u05d4\u05d9\u05d4 \u05dc\u05da, \u05dc\u05d0\u05d9\u05d6\u05d4 \u05d0\u05d6\u05d5\u05e8, \u05d5\u05e2\u05d3 \u05de\u05ea\u05d9 \u05d4\u05d5\u05d0 \u05d1\u05ea\u05d5\u05e7\u05e3?",
            "\u05e6\u05d9\u05dc\u05d5\u05dd \u05d4\u05ea\u05d5 \u05d5\u05ea\u05d5\u05e7\u05e4\u05d5",
            (
                "\u05ea\u05d5",
                "\u05d0\u05d6\u05d5\u05e8\u05d9",
                "\u05e0\u05db\u05d4",
                "\u05ea\u05d5\u05e9\u05d1",
            ),
        ),
        Ground(
            "not_driver",
            "\u05d4\u05e8\u05db\u05d1 \u05dc\u05d0 \u05d4\u05d9\u05d4 \u05d1\u05d7\u05d6\u05e7\u05ea\u05d9 \u05d1\u05d6\u05de\u05df \u05d4\u05d3\u05d5\u05d7",
            "gen-not-driver",
            "\u05de\u05d4 \u05e7\u05e8\u05d4 \u05dc\u05e8\u05db\u05d1? (\u05dc\u05de\u05e9\u05dc: \u05e0\u05de\u05db\u05e8 \u05d1\u05ea\u05d0\u05e8\u05d9\u05da \u05de\u05e1\u05d5\u05d9\u05dd, \u05e0\u05d2\u05e0\u05d1)",
            "\u05d0\u05d9\u05e9\u05d5\u05e8 \u05d4\u05e2\u05d1\u05e8\u05ea \u05d1\u05e2\u05dc\u05d5\u05ea \u05d0\u05d5 \u05d0\u05d9\u05e9\u05d5\u05e8 \u05de\u05e9\u05d8\u05e8\u05d4",
            (),
        ),
        Ground(
            "details_error",
            "\u05d9\u05e9 \u05d1\u05d3\u05d5\u05d7 \u05e4\u05e8\u05d8\u05d9\u05dd \u05e9\u05d2\u05d5\u05d9\u05d9\u05dd",
            "gen-details",
            "\u05d0\u05d9\u05d6\u05d4 \u05e4\u05e8\u05d8 \u05d1\u05d3\u05d5\u05d7 \u05e9\u05d2\u05d5\u05d9, \u05d5\u05de\u05d4 \u05d4\u05e4\u05e8\u05d8 \u05d4\u05e0\u05db\u05d5\u05df?",
            "\u05e8\u05d9\u05e9\u05d9\u05d5\u05df \u05e8\u05db\u05d1 \u05d0\u05d5 \u05de\u05e1\u05de\u05da \u05e9\u05de\u05e8\u05d0\u05d4 \u05d0\u05ea \u05d4\u05e4\u05e8\u05d8 \u05d4\u05e0\u05db\u05d5\u05df",
            (),
        ),
        Ground(
            "emergency",
            "\u05d7\u05e0\u05d9\u05ea\u05d9 \u05db\u05da \u05d1\u05d2\u05dc\u05dc \u05de\u05e6\u05d1 \u05d7\u05d9\u05e8\u05d5\u05dd",
            "gen-emergency",
            "\u05de\u05d4 \u05d4\u05d9\u05d4 \u05de\u05e6\u05d1 \u05d4\u05d7\u05d9\u05e8\u05d5\u05dd, \u05d5\u05de\u05ea\u05d9?",
            "\u05de\u05e1\u05de\u05da \u05e9\u05de\u05ea\u05e2\u05d3 \u05d0\u05ea \u05d4\u05d0\u05d9\u05e8\u05d5\u05e2",
            (),
        ),
        Ground(
            "not_committed",
            "לפי הבנתי, העבירה המתוארת לא בוצעה",
            "gen-cancel-grounds",
            "מה בפרטי הדוח או בתיאור האירוע אינו נכון?",
            "מסמך או צילום רלוונטי",
            (),
        ),
        Ground(
            "breakdown",
            "הרכב התקלקל ונוצר צורך לעצור",
            "gen-cancel-grounds",
            "מתי אירעה התקלה ומה היה מיקומה?",
            "תיעוד מוסך, גרר או האירוע",
            (),
        ),
        Ground(
            "officer_instruction",
            "פעלתי לפי הנחיה שקיבלתי מגורם מוסמך",
            "gen-cancel-grounds",
            "מה נאמר, על ידי מי ומתי?",
            "תיעוד ההנחיה או פרטי עד",
            (),
        ),
        Ground(
            "markings_conflict",
            "היה פער בין התמרור לסימון הדרך",
            "gen-cancel-grounds",
            "מה היה מנוגד בין התמרור לסימון הדרך?",
            "צילום המקום",
            (),
        ),
        Ground(
            "app_failure",
            "ניסיתי לשלם אך נתקלתי בתקלה באפליקציה",
            "gen-cancel-grounds",
            "באיזו אפליקציה השתמשת ואיזו תקלה הופיעה?",
            "צילום מסך או פרטי ניסיון תשלום",
            (),
        ),
        Ground(
            "replacement_vehicle",
            "השתמשתי ברכב חלופי או שכור",
            "gen-cancel-grounds",
            "מדוע השתמשת ברכב חלופי ומה הקשר שלך אליו?",
            "הסכם שכירות או אישור רכב חלופי",
            (),
        ),
        Ground(
            "special_entitlement",
            "ייתכן שחלה עליי זכאות חניה מיוחדת",
            "gen-cancel-grounds",
            "איזו זכאות מיוחדת רלוונטית?",
            "מסמך המאשר את הזכאות",
            (),
        ),
        Ground(
            "inspector_conduct",
            "ברצוני לבקש בדיקה של התנהלות הפקח",
            "gen-cancel-grounds",
            "תאר/י מה ראית או חווית, בלי להסיק מסקנות.",
            "תיעוד או פרטי עדים",
            (),
        ),
        Ground(
            "media_evidence",
            "יש תיעוד חזותי שעשוי לסייע בבדיקת האירוע",
            "gen-cancel-grounds",
            "מה ניתן לראות או לשמוע בתיעוד?",
            "צילום או סרטון",
            (),
        ),
        Ground(
            "exceptional",
            "היו נסיבות אישיות חריגות בזמן האירוע",
            "gen-cancel-grounds",
            "מהן הנסיבות המיוחדות ומתי התרחשו?",
            "תיעוד תומך, אם קיים",
            (),
        ),
        Ground(
            "other",
            "נסיבות נוספות שאבקש להציג",
            "gen-cancel-grounds",
            "מה חשוב שנדע על נסיבות הדוח?",
            "כל מסמך או צילום רלוונטי",
            (),
        ),
    )
}

_HEADER = re.compile(r"^## \[(?P<id>[a-z0-9-]+)\] (?P<title>.+)$")


def _parse(path: Path) -> list[Rule]:
    """Read a rules file into rules: each section that starts with a header carrying an id and a
    title becomes one rule.
    """
    out: list[Rule] = []
    current: tuple[str, str] | None = None
    body: list[str] = []
    for line in [*path.read_text(encoding="utf-8").splitlines(), "## [end] end"]:
        m = _HEADER.match(line)
        if m:
            if current:
                out.append(Rule(current[0], current[1], "\n".join(body).strip(), path.name))
            current, body = (m["id"], m["title"].strip()), []
        elif current:
            body.append(line)
    return out


@cache
def load_rules() -> dict[str, Rule]:
    """Load all the rules from the rules folder, by id."""
    return {r.id: r for path in sorted(RULES_DIR.glob("*.md")) for r in _parse(path)}


def normalize_authority(raw: str | None) -> str | None:
    """Map free text (from the ticket or the user) to a known authority key, or None."""
    if not raw:
        return None
    value = raw.strip().lower()
    if value in AUTHORITIES:
        return value
    for a in AUTHORITIES.values():
        if a.name.lower() in value or any(alias in value for alias in a.aliases):
            return a.key
    return None


_TEL_AVIV_CITY = re.compile(
    r"(?<![\w\u0590-\u05ff])(?:"
    r"תל\s*[-־–—]?\s*אביב(?:\s*[-־–—]?\s*יפו)?|"
    r"ת[\"׳״']?א|"
    r"tel\s*[-‐‑‒–—]?\s*aviv(?:\s*[-‐‑‒–—]?\s*yafo)?"
    r")(?![\w\u0590-\u05ff])",
    re.IGNORECASE,
)


def location_identifies_tel_aviv(location: str | None) -> bool:
    """Recognize explicit city names in an address, never street names alone."""
    if not location:
        return False
    normalized = unicodedata.normalize("NFKC", location).replace("׳", "'").replace("״", '"')
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return bool(_TEL_AVIV_CITY.search(normalized))


@dataclass(frozen=True)
class DeadlineCheck:
    """The appeal deadline check: the deadline date, the days left, a status (ok, soon, passed or
    unknown) and the rule it comes from.
    """

    deadline: date | None
    days_left: int | None
    status: str  # "ok" | "soon" | "passed" | "unknown"
    rule_id: str | None = None


def check_deadline(violation_date: date, today: date) -> DeadlineCheck | None:
    """No verified, effective legal deadline rule is currently configured.

    Keep the nullable API contract while failing closed. The dates are accepted to retain the
    call signature for existing integrations, but must never be used to infer a deadline.
    """
    del violation_date, today
    return None


def relevant_rules(authority: str | None, reason: str | None, ground: str | None) -> list[Rule]:
    """Rules to show/cite: the authority's route, the deadline, the chosen ground's rule, and any
    ground rules whose keywords appear in the violation reason."""
    rules = load_rules()
    ids: list[str] = []
    if authority in AUTHORITIES:
        ids.append(AUTHORITIES[authority].route_rule)
    ids += ["gen-cancel-grounds"]
    if ground in GROUNDS:
        ids.append(GROUNDS[ground].rule_id)
    text = (reason or "").lower()
    for g in GROUNDS.values():
        if any(k in text for k in g.keywords):
            ids.append(g.rule_id)
    return [rules[i] for i in dict.fromkeys(ids) if i in rules]
