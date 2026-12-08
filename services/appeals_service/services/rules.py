"""Small, deterministic rules corpus for appeals (FR-16: route and deadline checked against the
authority). Every rule the draft cites comes from these files, never from a model."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cache
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
DEADLINE_DAYS = 90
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


def normalize_authority(raw: str | None) -> str | None:
    """Map a complete authority label or alias without matching incidental address text."""
    if not raw:
        return None
    value = raw.strip().lower()
    if value in AUTHORITIES:
        return value
    for a in AUTHORITIES.values():
        if value == a.name.lower() or value in a.aliases:
            return a.key
    for prefix in ("\u05e2\u05d9\u05e8\u05d9\u05d9\u05ea ", "\u05e2\u05d9\u05e8\u05d9\u05ea "):
        if value.startswith(prefix):
            stripped = value[len(prefix) :]
            for a in AUTHORITIES.values():
                if stripped == a.name.lower() or stripped in a.aliases:
                    return a.key
    return None


@dataclass(frozen=True)
class DeadlineCheck:
    deadline: date | None
    days_left: int | None
    status: str  # "ok" | "soon" | "passed" | "unknown"
    basis: str | None = None
    source: str | None = None
    rule_id: str = "gen-deadline"


def check_deadline(receipt_date: date | None, today: date) -> DeadlineCheck:
    """Calculate only from a confirmed receipt date; otherwise leave the deadline unknown."""
    if receipt_date is None:
        return DeadlineCheck(None, None, "unknown")
    deadline = receipt_date + timedelta(days=30)
    days_left = (deadline - today).days
    if days_left < 0:
        status = "passed"
    elif days_left <= DEADLINE_SOON_DAYS:
        status = "soon"
    else:
        status = "ok"
    return DeadlineCheck(
        deadline,
        days_left,
        status,
        basis="receipt_date",
        source="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
    )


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
