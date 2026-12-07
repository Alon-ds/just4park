"""Small, deterministic rules corpus for appeals (FR-16: route and deadline checked against the
authority). Every rule the draft cites comes from these files, never from a model."""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cache
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
DEADLINE_SOON_DAYS = 14


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    text: str
    source: str  # file name, shown to the user as the citation's origin


@dataclass(frozen=True)
class Authority:
    key: str
    name: str
    route_rule: str
    aliases: tuple[str, ...]
    has_verified_procedures: bool = False


AUTHORITIES: dict[str, Authority] = {
    a.key: a
    for a in (
        Authority(
            "tel_aviv",
            "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1-\u05d9\u05e4\u05d5",
            "tlv-route",
            (
                "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05ea\u05dc \u05d0\u05d1\u05d9\u05d1",
                "\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea \u05ea\u05dc-\u05d0\u05d1\u05d9\u05d1",
                "\u05ea\u05dc \u05d0\u05d1\u05d9\u05d1",
                "\u05ea\u05dc-\u05d0\u05d1\u05d9\u05d1",
                "\u05ea\u05dc \u05d0\u05d1\u05d9\u05d1 \u05d9\u05e4\u05d5",
                '\u05ea"\u05d0',
                "\u05ea\u05d0",
                "tel aviv",
                "tel-aviv",
                "tel aviv-yafo",
                "tel aviv yafo",
                "tlv",
            ),
            has_verified_procedures=True,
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
    )
}

_HEADER = re.compile(r"^## \[(?P<id>[a-z0-9-]+)\] (?P<title>.+)$")


def _parse(path: Path) -> list[Rule]:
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
    return {r.id: r for path in sorted(RULES_DIR.glob("*.md")) for r in _parse(path)}


def _normalize_hebrew(text: str) -> str:
    """Unicode-normalize, strip punctuation/diacritics, lowercase for authority matching."""
    text = unicodedata.normalize("NFKC", text.strip())
    # Remove Hebrew niqqud (vowel points U+0591..U+05C7) and common punctuation
    text = re.sub(r"[֑-ׇ]", "", text)
    text = re.sub(r'["""\'`׳״.,;:()\[\]{}!?/\\]', "", text)
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text


@dataclass(frozen=True)
class AuthorityMatch:
    key: str | None
    recognized: bool
    has_verified_procedures: bool


def normalize_authority(raw: str | None) -> str | None:
    """Map free text (from the ticket or the user) to a known authority key, or None."""
    return resolve_authority(raw).key


def resolve_authority(raw: str | None) -> AuthorityMatch:
    """Improved authority resolution: exact match on aliases, no substring false positives."""
    if not raw:
        return AuthorityMatch(key=None, recognized=False, has_verified_procedures=False)
    value = _normalize_hebrew(raw)
    if not value:
        return AuthorityMatch(key=None, recognized=False, has_verified_procedures=False)
    # Exact key match
    if value in AUTHORITIES:
        a = AUTHORITIES[value]
        return AuthorityMatch(
            key=a.key, recognized=True, has_verified_procedures=a.has_verified_procedures
        )
    # Exact match on canonical name or alias (after normalization)
    for a in AUTHORITIES.values():
        normalized_name = _normalize_hebrew(a.name)
        if value == normalized_name:
            return AuthorityMatch(
                key=a.key, recognized=True, has_verified_procedures=a.has_verified_procedures
            )
        for alias in a.aliases:
            if value == _normalize_hebrew(alias):
                return AuthorityMatch(
                    key=a.key, recognized=True, has_verified_procedures=a.has_verified_procedures
                )
    # Full-phrase containment: the entire alias must appear as a word boundary in the input
    for a in AUTHORITIES.values():
        normalized_name = _normalize_hebrew(a.name)
        if _full_phrase_match(value, normalized_name):
            return AuthorityMatch(
                key=a.key, recognized=True, has_verified_procedures=a.has_verified_procedures
            )
        for alias in a.aliases:
            norm_alias = _normalize_hebrew(alias)
            if len(norm_alias) >= 2 and _full_phrase_match(value, norm_alias):
                return AuthorityMatch(
                    key=a.key, recognized=True, has_verified_procedures=a.has_verified_procedures
                )
    return AuthorityMatch(key=None, recognized=False, has_verified_procedures=False)


def _full_phrase_match(text: str, phrase: str) -> bool:
    """Check if phrase appears as a complete segment in text (not a substring of another word)."""
    idx = text.find(phrase)
    if idx < 0:
        return False
    before = text[idx - 1] if idx > 0 else " "
    after = text[idx + len(phrase)] if idx + len(phrase) < len(text) else " "
    return before in (" ", "-", ",") and after in (" ", "-", ",")


# --- APP-206: Procedure-specific deadline engine ---


class DeadlineTrigger:
    """Which date triggers a deadline calculation."""

    VIOLATION_DATE = "violation_date"
    ISSUE_DATE = "issue_date"
    NOTICE_RECEIPT_DATE = "notice_receipt_date"
    PAYMENT_DEADLINE = "payment_deadline"


@dataclass(frozen=True)
class DeadlineRule:
    rule_id: str
    authority: str | None  # None = default
    fine_types: tuple[str, ...] | None  # None = all
    legal_notice_type: str | None  # None = all
    trigger: str  # DeadlineTrigger value
    days: int
    effective_from: date | None = None
    effective_until: date | None = None
    source_url: str | None = None
    last_verified: date | None = None
    enabled: bool = True
    notes: str = ""


# Verified deadline rules; only Tel Aviv parking is verified, rest use conservative defaults.
DEADLINE_RULES: list[DeadlineRule] = [
    DeadlineRule(
        rule_id="tlv-parking-cancel-90",
        authority="tel_aviv",
        fine_types=("parking",),
        legal_notice_type=None,
        trigger=DeadlineTrigger.ISSUE_DATE,
        days=90,
        effective_from=None,
        effective_until=date(2026, 2, 7),
        source_url="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        last_verified=date(2026, 12, 7),
        enabled=True,
        notes="Pre-reform: 90 days from fine issue date for cancellation request",
    ),
    DeadlineRule(
        rule_id="tlv-parking-cancel-post-reform",
        authority="tel_aviv",
        fine_types=("parking",),
        legal_notice_type=None,
        trigger=DeadlineTrigger.ISSUE_DATE,
        days=90,
        effective_from=date(2026, 2, 8),
        effective_until=None,
        source_url="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        last_verified=date(2026, 12, 7),
        enabled=True,
        notes="Post-reform: deadline may differ by notice type; 90 days is conservative default",
    ),
    DeadlineRule(
        rule_id="default-cancel-90",
        authority=None,
        fine_types=None,
        legal_notice_type=None,
        trigger=DeadlineTrigger.VIOLATION_DATE,
        days=90,
        effective_from=None,
        effective_until=None,
        source_url=None,
        last_verified=None,
        enabled=True,
        notes="Conservative default when authority-specific rules are unavailable",
    ),
]


@dataclass(frozen=True)
class DeadlineCheck:
    deadline: date | None
    days_left: int | None
    status: str  # "ok" | "soon" | "passed" | "unknown"
    rule_id: str = "gen-deadline"
    trigger_date_used: str | None = None
    trigger_date_value: date | None = None
    source_url: str | None = None
    needs_receipt_date: bool = False


def check_deadline(
    violation_date: date,
    today: date,
    *,
    issue_date: date | None = None,
    receipt_date: date | None = None,
    payment_deadline_date: date | None = None,
    authority: str | None = None,
    fine_type: str | None = None,
    legal_notice_type: str | None = None,
) -> DeadlineCheck:
    """Calculate deadline using the best matching rule."""
    rule = _find_deadline_rule(authority, fine_type, legal_notice_type, violation_date)
    if rule is None:
        return DeadlineCheck(
            deadline=None,
            days_left=None,
            status="unknown",
            trigger_date_used=None,
            trigger_date_value=None,
        )

    trigger_dates: dict[str, date | None] = {
        DeadlineTrigger.VIOLATION_DATE: violation_date,
        DeadlineTrigger.ISSUE_DATE: issue_date or violation_date,
        DeadlineTrigger.NOTICE_RECEIPT_DATE: receipt_date,
        DeadlineTrigger.PAYMENT_DEADLINE: payment_deadline_date,
    }
    trigger_value = trigger_dates.get(rule.trigger)

    if trigger_value is None:
        needs_receipt = rule.trigger == DeadlineTrigger.NOTICE_RECEIPT_DATE
        return DeadlineCheck(
            deadline=None,
            days_left=None,
            status="unknown",
            rule_id=rule.rule_id,
            trigger_date_used=rule.trigger,
            trigger_date_value=None,
            source_url=rule.source_url,
            needs_receipt_date=needs_receipt,
        )

    deadline = trigger_value + timedelta(days=rule.days)
    days_left = (deadline - today).days
    if days_left < 0:
        status = "passed"
    elif days_left <= DEADLINE_SOON_DAYS:
        status = "soon"
    else:
        status = "ok"
    return DeadlineCheck(
        deadline=deadline,
        days_left=days_left,
        status=status,
        rule_id=rule.rule_id,
        trigger_date_used=rule.trigger,
        trigger_date_value=trigger_value,
        source_url=rule.source_url,
    )


def _find_deadline_rule(
    authority: str | None,
    fine_type: str | None,
    legal_notice_type: str | None,
    reference_date: date | None,
) -> DeadlineRule | None:
    best: DeadlineRule | None = None
    best_score = -1
    for rule in DEADLINE_RULES:
        if not rule.enabled:
            continue
        if rule.effective_from and reference_date and reference_date < rule.effective_from:
            continue
        if rule.effective_until and reference_date and reference_date > rule.effective_until:
            continue
        score = 0
        if rule.authority is not None:
            if rule.authority != authority:
                continue
            score += 4
        if rule.fine_types is not None:
            if fine_type not in rule.fine_types:
                continue
            score += 2
        if rule.legal_notice_type is not None:
            if rule.legal_notice_type != legal_notice_type:
                continue
            score += 1
        if score > best_score:
            best = rule
            best_score = score
    return best


def relevant_rules(authority: str | None, reason: str | None, ground: str | None) -> list[Rule]:
    """Rules to show/cite: the authority's route, the deadline, the chosen ground's rule, and any
    ground rules whose keywords appear in the violation reason."""
    rules = load_rules()
    ids: list[str] = []
    if authority in AUTHORITIES:
        ids.append(AUTHORITIES[authority].route_rule)
    ids += ["gen-deadline", "gen-cancel-grounds"]
    if ground in GROUNDS:
        ids.append(GROUNDS[ground].rule_id)
    text = (reason or "").lower()
    for g in GROUNDS.values():
        if any(k in text for k in g.keywords):
            ids.append(g.rule_id)
    return [rules[i] for i in dict.fromkeys(ids) if i in rules]
