"""Approved appeal packages for the local human-operated browser."""

from dataclasses import dataclass
from typing import Any

from services.shared.config import settings

DEMO = "demo"
AUTHORITY = "authority"
MUNICIPAL = "municipal"


@dataclass(frozen=True)
class SiteProfile:
    """What is known about an authority's online form: its address, whether its field labels were
    checked against the live form, and a note.
    """

    authority: str
    start_url: str
    verified_fields: bool  # True only when the field labels were checked against the live form
    note: str


# The official cancellation entry point redirects to a separate identification step.
# Later fields remain unverified, so automated filling stays gated.
PROFILES: dict[str, SiteProfile] = {
    "tel_aviv": SiteProfile(
        authority="tel_aviv",
        start_url="https://parking.tel-aviv.gov.il/ParkingReports?reportType=cancel",
        verified_fields=False,
        note=(
            "אתר העירייה מפנה תחילה להזדהות. יש להשלים את האימות בעצמך. "
            "שדות הטופס שאחרי ההזדהות עדיין לא אומתו למילוי אוטומטי; "
            "הפרטים והנוסח זמינים להעתקה ב־Just4Park. "
            "בדוק את הטופס ושלח אותו בעצמך בלבד."
        ),
    ),
}
MUNICIPAL_PROFILE = SiteProfile(
    authority="tel_aviv",
    start_url="https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx",
    verified_fields=False,
    note="דוח עירוני: יש לאשר את סוג ההודעה והמזהה המודפסים בדוח, השלם CAPTCHA והזדהות, ובדוק את יתר השדות לפני שליחה.",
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
    "address": ["כתובת המבקש", "כתובת מגורים", "כתובת"],
    "phone": ["מספר טלפון נייד", "טלפון נייד", "טלפון"],
    "email": ["דואר אלקטרוני", 'כתובת דוא"ל', 'דוא"ל'],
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
    "violation_time": "שעה",
    "location": "מיקום",
    "violation_reason": "תיאור העבירה",
    "amount": "סכום",
    "ticket_number": "\u05de\u05e1\u05e4\u05e8 \u05d3\u05d5\u05d7",
    "vehicle_plate": "\u05de\u05e1\u05e4\u05e8 \u05e8\u05db\u05d1",
    "id_number": "\u05ea\u05e2\u05d5\u05d3\u05ea \u05d6\u05d4\u05d5\u05ea",
    "full_name": "\u05e9\u05dd \u05de\u05dc\u05d0",
    "address": "כתובת המבקש",
    "phone": "טלפון",
    "email": "דואר אלקטרוני",
    "violation_date": "\u05ea\u05d0\u05e8\u05d9\u05da \u05d4\u05d3\u05d5\u05d7",
    "letter": "\u05e0\u05d5\u05e1\u05d7 \u05d4\u05d1\u05e7\u05e9\u05d4",
}


def demo_form_url() -> str:
    """The address of the demo form from the settings."""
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
    personal_confirmed: bool = False,
) -> dict[str, Any]:
    """Build the data for filling the municipal form in the user's own browser: the letter text and
    its hash, and the field values. An uncertain, problematic or not-yet-confirmed personal
    field is left empty, so nothing unverified is filled in.
    """
    profile = (
        (MUNICIPAL_PROFILE if authority == "tel_aviv" else None)
        if target == MUNICIPAL
        else PROFILES.get(authority or "")
        if target == AUTHORITY
        else None
    )
    if target != DEMO and profile is None:
        raise ValueError("no site profile for this authority")
    start_url = profile.start_url if profile else demo_form_url()

    def value(name: str) -> str | None:
        """The value of a field for the form, or None when it is uncertain, has a problem, or is a
        personal detail that the user has not confirmed.
        """
        field = fields.get(name) or {}
        if profile and (
            field.get("uncertain")
            or field.get("problem")
            or (name.startswith("applicant_") and not personal_confirmed)
        ):
            return None
        v = field.get("value")
        return str(v) if v not in (None, "") else None

    raw = {
        "ticket_number": value("ticket_number"),
        "vehicle_plate": value("vehicle_plate"),
        "violation_date": value("violation_date"),
        "full_name": (full_name or "").strip() or value("applicant_full_name"),
        "id_number": (id_number or "").strip() or value("applicant_id_number"),
        "address": value("applicant_address"),
        "phone": value("applicant_phone"),
        "email": value("applicant_email"),
        "letter": letter,
    }
    if profile:
        raw.update(
            {
                name: value(name)
                for name in ("violation_time", "location", "violation_reason", "amount")
            }
        )
    return {
        "version": 1,
        "authority": authority,
        "category": {AUTHORITY: "regular_parking_ticket", MUNICIPAL: "scooter_ticket"}.get(target),
        "filing_category": "cancel_or_object" if target == MUNICIPAL else "cancel_parking",
        "attachments": [],
        "appeal_id": appeal_id,
        "target": target,
        "is_demo": profile is None,
        "start_url": start_url,
        "verified_fields": bool(profile and profile.verified_fields),
        "adapter": "municipal_scooter"
        if target == MUNICIPAL
        else "parking"
        if target == AUTHORITY
        else "demo",
        "note": profile.note
        if profile
        else "\u05d8\u05d5\u05e4\u05e1 \u05d4\u05d3\u05d2\u05de\u05d4 \u05e9\u05dc Just4Park. \u05e9\u05d5\u05dd \u05d3\u05d1\u05e8 \u05dc\u05d0 \u05e0\u05e9\u05dc\u05d7 \u05dc\u05e8\u05e9\u05d5\u05ea. \u05d1\u05e1\u05d5\u05e3 \u05d9\u05d5\u05e6\u05d2 \u05de\u05e1\u05e4\u05e8 \u05d0\u05e1\u05de\u05db\u05ea\u05d0 \u05dc\u05d3\u05d5\u05d2\u05de\u05d4.",
        "text_hash": text_hash,
        "fields": [
            {
                "key": k,
                "title": FIELD_TITLES[k],
                "labels": LABELS[k] if not profile else [],
                "value": v,
            }
            for k, v in raw.items()
            if v is not None
        ],
        "never_submit": True,
    }
