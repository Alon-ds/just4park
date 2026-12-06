"""Autofill package for the user's own browser (FR-17, human in the loop).

The service never submits anything. It hands the user a package that ``scripts/appeal_autofill.py``
opens locally in a visible browser: it fills the fields it can find by their labels, shows a
side panel with every value to copy, and never presses "send". The user reads the filled form,
ticks any declarations and presses "send" themselves."""

from dataclasses import dataclass
from typing import Any

from services.shared.config import settings

DEMO = "demo"
AUTHORITY = "authority"


@dataclass(frozen=True)
class SiteProfile:
    authority: str
    start_url: str
    verified_fields: bool  # True only when the field labels were checked against the live form
    authorization_status: str
    note: str


# The live Tel Aviv page lists the cancellation forms. Its form fields have not been mapped, so the
# script fills what it can by label and the side panel covers the rest.
PROFILES: dict[str, SiteProfile] = {
    "tel_aviv": SiteProfile(
        authority="tel_aviv",
        start_url="https://www.tel-aviv.gov.il/About/Pages/CancelReports.aspx",
        verified_fields=False,
        authorization_status="not_authorized",
        note=(
            "\u05d6\u05d4 \u05d0\u05ea\u05e8 \u05d4\u05e2\u05d9\u05e8\u05d9\u05d9\u05d4 \u05d4\u05d0\u05de\u05d9\u05ea\u05d9. \u05d1\u05d7\u05e8 \u05d1\u05d5 \u05d0\u05ea \u05d4\u05d8\u05d5\u05e4\u05e1 \u05d4\u05de\u05ea\u05d0\u05d9\u05dd. \u05d4\u05de\u05e2\u05e8\u05db\u05ea \u05ea\u05e0\u05e1\u05d4 \u05dc\u05de\u05dc\u05d0 \u05e9\u05d3\u05d5\u05ea \u05dc\u05e4\u05d9 \u05d4\u05db\u05d5\u05ea\u05e8\u05d5\u05ea "
            "\u05e9\u05dc\u05d4\u05dd, \u05d5\u05de\u05d4 \u05e9\u05dc\u05d0 \u05d9\u05de\u05d5\u05dc\u05d0 \u05de\u05d5\u05e4\u05d9\u05e2 \u05d1\u05d7\u05dc\u05d5\u05e0\u05d9\u05ea \u05d4\u05e6\u05d3 \u05dc\u05d4\u05e2\u05ea\u05e7\u05d4. \u05d0\u05ea\u05d4 \u05dc\u05d5\u05d7\u05e5 \u05e2\u05dc \u05e9\u05dc\u05d9\u05d7\u05d4 \u05d1\u05e2\u05e6\u05de\u05da."
        ),
    ),
}


def authority_target_available(authority: str | None) -> bool:
    profile = PROFILES.get(authority or "")
    return bool(
        settings.MUNICIPALITY_AUTOMATION_ENABLED
        and profile
        and profile.verified_fields
        and profile.authorization_status == "authorized"
    )


# Label text the script looks for, per value. First match wins.
LABELS: dict[str, list[str]] = {
    "ticket_number": [
        "\u05de\u05e1\u05e4\u05e8 \u05d3\u05d5\u05d7",
        "\u05de\u05e1' \u05d3\u05d5\u05d7",
        "\u05de\u05e1\u05e4\u05e8 \u05d4\u05d3\u05d5\u05d7",
        "\u05de\u05e1 \u05d3\u05d5\u05d7",
    ],
    "vehicle_plate": [
        "\u05de\u05e1\u05e4\u05e8 \u05e8\u05db\u05d1",
        "\u05de\u05e1' \u05e8\u05db\u05d1",
        "\u05de\u05e1\u05e4\u05e8 \u05d4\u05e8\u05db\u05d1",
        "\u05de\u05e1 \u05e8\u05db\u05d1",
    ],
    "id_number": [
        "\u05ea\u05e2\u05d5\u05d3\u05ea \u05d6\u05d4\u05d5\u05ea",
        "\u05de\u05e1\u05e4\u05e8 \u05d6\u05d4\u05d5\u05ea",
        "\u05ea.\u05d6",
        '\u05ea"\u05d6',
    ],
    "full_name": [
        "\u05e9\u05dd \u05de\u05dc\u05d0",
        "\u05e9\u05dd \u05d4\u05de\u05d1\u05e7\u05e9",
        "\u05e9\u05dd",
    ],
    "violation_date": [
        "\u05ea\u05d0\u05e8\u05d9\u05da \u05d4\u05d3\u05d5\u05d7",
        "\u05ea\u05d0\u05e8\u05d9\u05da \u05d4\u05e2\u05d1\u05d9\u05e8\u05d4",
    ],
    "letter": [
        "\u05e0\u05d9\u05de\u05d5\u05e7\u05d9 \u05d4\u05d1\u05e7\u05e9\u05d4",
        "\u05e0\u05d9\u05de\u05d5\u05e7",
        "\u05e4\u05d9\u05e8\u05d5\u05d8 \u05d4\u05d1\u05e7\u05e9\u05d4",
        "\u05ea\u05d5\u05db\u05df \u05d4\u05d1\u05e7\u05e9\u05d4",
        "\u05d4\u05e1\u05d1\u05e8",
    ],
}

FIELD_TITLES = {
    "ticket_number": "\u05de\u05e1\u05e4\u05e8 \u05d3\u05d5\u05d7",
    "vehicle_plate": "\u05de\u05e1\u05e4\u05e8 \u05e8\u05db\u05d1",
    "id_number": "\u05ea\u05e2\u05d5\u05d3\u05ea \u05d6\u05d4\u05d5\u05ea",
    "full_name": "\u05e9\u05dd \u05de\u05dc\u05d0",
    "violation_date": "\u05ea\u05d0\u05e8\u05d9\u05da \u05d4\u05d3\u05d5\u05d7",
    "letter": "\u05e0\u05d5\u05e1\u05d7 \u05d4\u05d1\u05e7\u05e9\u05d4",
}


def demo_form_url() -> str:
    return settings.APPEALS_DEMO_FORM_URL


def build_package(
    *,
    appeal_id: str,
    target: str,
    authority: str | None,
    fields: dict[str, Any],
    letter: str,
    text_hash: str,
    full_name: str | None,
    id_number: str | None,
) -> dict[str, Any]:
    profile = PROFILES.get(authority or "") if target == AUTHORITY else None
    if target == AUTHORITY and profile is None:
        raise ValueError("no site profile for this authority")
    if target == AUTHORITY and not authority_target_available(authority):
        raise ValueError("municipality automation is not authorized and enabled")
    start_url = profile.start_url if profile else demo_form_url()

    def value(name: str) -> str | None:
        v = (fields.get(name) or {}).get("value")
        return str(v) if v not in (None, "") else None

    raw = {
        "ticket_number": value("ticket_number"),
        "vehicle_plate": value("vehicle_plate"),
        "violation_date": value("violation_date"),
        "full_name": (full_name or "").strip() or None,
        "id_number": (id_number or "").strip() or None,
        "letter": letter,
    }
    return {
        "version": 1,
        "appeal_id": appeal_id,
        "target": target,
        "automation_authorized": authority_target_available(authority)
        if target == AUTHORITY
        else False,
        "is_demo": profile is None,
        "start_url": start_url,
        "verified_fields": bool(profile and profile.verified_fields),
        "note": profile.note
        if profile
        else "\u05d8\u05d5\u05e4\u05e1 \u05d4\u05d3\u05d2\u05de\u05d4 \u05e9\u05dc Just4Park. \u05e9\u05d5\u05dd \u05d3\u05d1\u05e8 \u05dc\u05d0 \u05e0\u05e9\u05dc\u05d7 \u05dc\u05e8\u05e9\u05d5\u05ea. \u05d1\u05e1\u05d5\u05e3 \u05d9\u05d5\u05e6\u05d2 \u05de\u05e1\u05e4\u05e8 \u05d0\u05e1\u05de\u05db\u05ea\u05d0 \u05dc\u05d3\u05d5\u05d2\u05de\u05d4.",
        "text_hash": text_hash,
        "fields": [
            {"key": k, "title": FIELD_TITLES[k], "labels": LABELS[k], "value": v}
            for k, v in raw.items()
            if v is not None
        ],
        "never_submit": True,
    }
