"""Clarification questions and the appeal letter (FR-16).

The letter is assembled from a fixed Hebrew template. Its facts come only from fields the user
confirmed and text the user typed; its grounds only from the closed list in ``rules.GROUNDS``;
its citations only from the rules corpus. Nothing here calls a model, so nothing can be invented."""

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from services.appeals_service.services.rules import (
    AUTHORITIES,
    GROUNDS,
    DeadlineCheck,
    Rule,
    check_deadline,
    load_rules,
    relevant_rules,
)

PLACEHOLDER = re.compile(
    r"\[[^\]]*(\u05e9\u05dd|\u05ea\u05e2\u05d5\u05d3\u05ea \u05d6\u05d4\u05d5\u05ea|\u05d4\u05e9\u05dc\u05dd)[^\]]*\]"
)
NAME_PLACEHOLDER = "[\u05e9\u05dd \u05de\u05dc\u05d0]"
ID_PLACEHOLDER = (
    "[\u05de\u05e1\u05e4\u05e8 \u05ea\u05e2\u05d5\u05d3\u05ea \u05d6\u05d4\u05d5\u05ea]"
)


@dataclass(frozen=True)
class Question:
    key: str
    text: str
    blocking: bool


@dataclass(frozen=True)
class Review:
    deadline: DeadlineCheck | None
    route: Rule | None
    rules: list[Rule]
    questions: list[Question]
    warnings: list[str]

    @property
    def can_draft(self) -> bool:
        return not any(q.blocking for q in self.questions)


def text_hash(body: str) -> str:
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _value(fields: dict[str, Any], name: str) -> Any:
    return (fields.get(name) or {}).get("value")


def review(
    fields: dict[str, Any],
    ground: str | None,
    user_facts: str | None,
    answers: dict[str, Any],
    today: date,
) -> Review:
    questions: list[Question] = []
    warnings: list[str] = []
    labels = {
        "ticket_number": "\u05de\u05e1\u05e4\u05e8 \u05d4\u05d3\u05d5\u05d7",
        "authority": "\u05d4\u05e8\u05e9\u05d5\u05ea \u05e9\u05d4\u05e0\u05e4\u05d9\u05e7\u05d4 \u05d0\u05ea \u05d4\u05d3\u05d5\u05d7",
        "violation_date": "\u05ea\u05d0\u05e8\u05d9\u05da \u05d4\u05e2\u05d1\u05d9\u05e8\u05d4",
        "violation_reason": "\u05e1\u05d9\u05d1\u05ea \u05d4\u05d3\u05d5\u05d7",
    }
    for name, label in labels.items():
        if not _value(fields, name):
            questions.append(
                Question(
                    f"field:{name}",
                    f"\u05d7\u05e1\u05e8 {label}. \u05d0\u05e0\u05d0 \u05d4\u05e9\u05dc\u05dd \u05d0\u05d5\u05ea\u05d5 \u05d1\u05d8\u05d5\u05e4\u05e1.",
                    True,
                )
            )
        elif (fields.get(name) or {}).get("uncertain"):
            questions.append(
                Question(
                    f"field:{name}",
                    f"{label} \u05e1\u05d5\u05de\u05df \u05db\u05dc\u05d0 \u05d5\u05d3\u05d0\u05d9. \u05d0\u05e0\u05d0 \u05d1\u05d3\u05d5\u05e7 \u05d5\u05ea\u05e7\u05df \u05d0\u05dd \u05e6\u05e8\u05d9\u05da.",
                    True,
                )
            )

    authority = _value(fields, "authority")
    route = None
    if authority in AUTHORITIES:
        route = load_rules().get(AUTHORITIES[authority].route_rule)
    elif authority:
        warnings.append(
            "\u05d0\u05d9\u05df \u05dc\u05e0\u05d5 \u05db\u05dc\u05dc\u05d9\u05dd \u05dc\u05e8\u05e9\u05d5\u05ea \u05d4\u05d6\u05d5. \u05d9\u05e9 \u05dc\u05d1\u05d3\u05d5\u05e7 \u05de\u05d5\u05dc \u05d4\u05e8\u05e9\u05d5\u05ea \u05d0\u05ea \u05d3\u05e8\u05da \u05d4\u05d4\u05d2\u05e9\u05d4 \u05d5\u05d0\u05ea \u05d4\u05de\u05d5\u05e2\u05d3 \u05dc\u05e4\u05e0\u05d9 \u05d4\u05e9\u05dc\u05d9\u05d7\u05d4."
        )

    deadline = None
    raw_date = _value(fields, "violation_date")
    if raw_date:
        try:
            deadline = check_deadline(date.fromisoformat(str(raw_date)), today)
        except ValueError:
            deadline = None
        if deadline and deadline.status == "unknown":
            if deadline.needs_receipt_date:
                questions.append(
                    Question(
                        "receipt_date",
                        "\u05de\u05ea\u05d9 \u05e7\u05d9\u05d1\u05dc\u05ea \u05d0\u05ea \u05d4\u05d4\u05d5\u05d3\u05e2\u05d4? "
                        "\u05d4\u05de\u05d5\u05e2\u05d3 \u05ea\u05dc\u05d5\u05d9 \u05d1\u05ea\u05d0\u05e8\u05d9\u05da \u05d4\u05e7\u05d1\u05dc\u05d4.",
                        True,
                    )
                )
            else:
                warnings.append(
                    "\u05dc\u05d0 \u05e0\u05d9\u05ea\u05df \u05dc\u05d7\u05e9\u05d1 \u05d0\u05ea \u05d4\u05de\u05d5\u05e2\u05d3 \u05d1\u05d0\u05d5\u05e4\u05df \u05d0\u05d5\u05d8\u05d5\u05de\u05d8\u05d9. "
                    "\u05d1\u05d3\u05d5\u05e7 \u05d0\u05ea \u05d4\u05de\u05d5\u05e2\u05d3 \u05de\u05d5\u05dc \u05d4\u05e8\u05e9\u05d5\u05ea \u05dc\u05e4\u05e0\u05d9 \u05d4\u05e9\u05dc\u05d9\u05d7\u05d4."
                )
        elif deadline and deadline.status == "passed" and deadline.deadline:
            questions.append(
                Question(
                    "deadline",
                    f"\u05d4\u05de\u05d5\u05e2\u05d3 \u05d4\u05de\u05d7\u05d5\u05e9\u05d1 \u05dc\u05d4\u05d2\u05e9\u05ea \u05d1\u05e7\u05e9\u05d4 \u05dc\u05d1\u05d9\u05d8\u05d5\u05dc ({deadline.deadline:%d/%m/%Y}) \u05e2\u05d1\u05e8. "
                    "\u05d0\u05dd \u05e7\u05d9\u05d1\u05dc\u05ea \u05d0\u05ea \u05d4\u05d3\u05d5\u05d7 \u05de\u05d0\u05d5\u05d7\u05e8 \u05d9\u05d5\u05ea\u05e8 \u05de\u05ea\u05d0\u05e8\u05d9\u05da \u05d4\u05e2\u05d1\u05d9\u05e8\u05d4, \u05d1\u05d3\u05d5\u05e7 \u05d0\u05ea \u05d4\u05de\u05d5\u05e2\u05d3 \u05de\u05d5\u05dc \u05d4\u05e8\u05e9\u05d5\u05ea.",
                    True,
                )
            )
        elif deadline and deadline.status == "soon" and deadline.days_left is not None:
            warnings.append(
                f"\u05e0\u05d5\u05ea\u05e8\u05d5 {deadline.days_left} \u05d9\u05de\u05d9\u05dd \u05d1\u05dc\u05d1\u05d3 \u05e2\u05d3 \u05d4\u05de\u05d5\u05e2\u05d3 \u05d4\u05de\u05d7\u05d5\u05e9\u05d1 \u05dc\u05d4\u05d2\u05e9\u05d4."
            )

    if ground not in GROUNDS:
        questions.append(
            Question(
                "ground",
                "\u05e2\u05dc \u05d0\u05d9\u05d6\u05d4 \u05e0\u05d9\u05de\u05d5\u05e7 \u05de\u05d1\u05d5\u05e1\u05e1\u05ea \u05d4\u05d1\u05e7\u05e9\u05d4?",
                True,
            )
        )
    else:
        g = GROUNDS[ground]
        if not (user_facts or "").strip():
            questions.append(Question("facts", g.facts_question, True))
        if not str(answers.get("evidence") or "").strip():
            questions.append(
                Question(
                    "evidence",
                    f"\u05d0\u05d9\u05d6\u05d5 \u05e8\u05d0\u05d9\u05d4 \u05ea\u05d5\u05db\u05dc \u05dc\u05e6\u05e8\u05e3? (\u05dc\u05de\u05e9\u05dc: {g.evidence_hint}). \u05d0\u05dd \u05d0\u05d9\u05df, \u05db\u05ea\u05d5\u05d1 '\u05d0\u05d9\u05df'.",
                    False,
                )
            )

    rules = relevant_rules(authority, _value(fields, "violation_reason"), ground)
    return Review(deadline, route, rules, questions, warnings)


def _first_sentence(text: str) -> str:
    m = re.match(r"(.+?[.!?])(\s|$)", text.replace("\n", " "))
    return (m.group(1) if m else text).strip()


def build_draft(
    fields: dict[str, Any],
    ground: str,
    user_facts: str,
    answers: dict[str, Any],
    today: date,
) -> tuple[str, list[dict[str, str]]]:
    """Return (letter body, citations). Caller must check ``review(...).can_draft`` first."""
    g = GROUNDS[ground]
    rules = load_rules()
    authority = _value(fields, "authority")
    authority_name = AUTHORITIES[authority].name if authority in AUTHORITIES else str(authority)
    ticket = _value(fields, "ticket_number")
    vdate = date.fromisoformat(str(_value(fields, "violation_date")))
    reason = _value(fields, "violation_reason")
    violation_time = _value(fields, "violation_time")
    violation_code = _value(fields, "violation_code")
    plate = _value(fields, "vehicle_plate")
    location = _value(fields, "location")
    inspector_note = _value(fields, "inspector_note")
    deadline = check_deadline(vdate, today)
    cited = [rules[g.rule_id], rules["gen-cancel-grounds"], rules["gen-deadline"]]
    citations = [
        {"id": r.id, "title": r.title, "source": r.source, "quote": _first_sentence(r.text)}
        for r in cited
    ]

    vehicle = (
        f"\u05dc\u05e8\u05db\u05d1 \u05e9\u05de\u05e1\u05e4\u05e8\u05d5 {plate}"
        if plate
        else "\u05dc\u05e8\u05db\u05d1\u05d9"
    )
    where = f" \u05d1{location}" if location else ""
    time_text = f" \u05d1\u05e9\u05e2\u05d4 {violation_time}" if violation_time else ""
    code_text = f', \u05dc\u05e4\u05d9 "{violation_code}"' if violation_code else ""
    note_text = (
        f' \u05d4\u05e2\u05e8\u05ea \u05d4\u05e4\u05e7\u05d7 \u05d1\u05d3\u05d5\u05d7: "{inspector_note}".'
        if inspector_note
        else ""
    )
    lines = [
        "\u05dc\u05db\u05d1\u05d5\u05d3",
        f"\u05d4\u05ea\u05d5\u05d1\u05e2 \u05d4\u05e2\u05d9\u05e8\u05d5\u05e0\u05d9, {authority_name}",
        "",
        f"\u05d4\u05e0\u05d3\u05d5\u05df: \u05d1\u05e7\u05e9\u05d4 \u05dc\u05d1\u05d9\u05d8\u05d5\u05dc \u05d3\u05d5\u05d7 \u05d7\u05e0\u05d9\u05d4 \u05de\u05e1\u05e4\u05e8 {ticket}",
        "",
        f'1. \u05d1\u05d9\u05d5\u05dd {vdate:%d/%m/%Y}{time_text} \u05e0\u05e8\u05e9\u05dd {vehicle} \u05d3\u05d5\u05d7 \u05de\u05e1\u05e4\u05e8 {ticket}{where}, \u05d1\u05d2\u05d9\u05df "{reason}"{code_text}.{note_text}',
        f"2. \u05d0\u05e0\u05d9 \u05de\u05d1\u05e7\u05e9/\u05ea \u05dc\u05d1\u05d8\u05dc \u05d0\u05ea \u05d4\u05d3\u05d5\u05d7 \u05de\u05d4\u05e0\u05d9\u05de\u05d5\u05e7 \u05d4\u05d1\u05d0: {g.label}.",
        f"3. \u05d4\u05e2\u05d5\u05d1\u05d3\u05d5\u05ea: {user_facts.strip()}",
    ]
    n = 4
    evidence = str(answers.get("evidence") or "").strip()
    if evidence and evidence != "\u05d0\u05d9\u05df":
        lines.append(
            f"{n}. \u05de\u05e6\u05d5\u05e8\u05e4\u05d5\u05ea \u05e8\u05d0\u05d9\u05d5\u05ea: {evidence}"
        )
        n += 1
    main = rules[g.rule_id]
    lines.append(f"{n}. {_first_sentence(main.text)} [\u05de\u05e7\u05d5\u05e8: {main.title}]")
    n += 1
    if deadline.deadline:
        lines.append(
            f"{n}. \u05d4\u05d1\u05e7\u05e9\u05d4 \u05de\u05d5\u05d2\u05e9\u05ea \u05d1\u05ea\u05d5\u05da \u05d4\u05de\u05d5\u05e2\u05d3: \u05d4\u05d3\u05d5\u05d7 \u05de\u05d9\u05d5\u05dd {vdate:%d/%m/%Y}, \u05d5\u05d4\u05de\u05d5\u05e2\u05d3 \u05d4\u05de\u05d7\u05d5\u05e9\u05d1 \u05dc\u05d4\u05d2\u05e9\u05d4 "
            f"\u05d4\u05d5\u05d0 {deadline.deadline:%d/%m/%Y}. [\u05de\u05e7\u05d5\u05e8: {rules['gen-deadline'].title}]"
        )
    else:
        lines.append(
            f"{n}. \u05d4\u05d1\u05e7\u05e9\u05d4 \u05de\u05d5\u05d2\u05e9\u05ea \u05dc\u05e4\u05e0\u05d9 \u05ea\u05d5\u05dd \u05d4\u05de\u05d5\u05e2\u05d3. "
            f"[\u05de\u05e7\u05d5\u05e8: {rules['gen-deadline'].title}]"
        )
    lines += [
        "",
        "\u05dc\u05d0\u05d5\u05e8 \u05d4\u05d0\u05de\u05d5\u05e8, \u05d0\u05d1\u05e7\u05e9 \u05dc\u05d1\u05d8\u05dc \u05d0\u05ea \u05d4\u05d3\u05d5\u05d7.",
        "",
        "\u05d1\u05db\u05d1\u05d5\u05d3 \u05e8\u05d1,",
        NAME_PLACEHOLDER,
        f"\u05ea.\u05d6. {ID_PLACEHOLDER}",
    ]
    return "\n".join(lines), citations


def unfilled_placeholders(body: str) -> list[str]:
    return [m.group(0) for m in PLACEHOLDER.finditer(body)]
