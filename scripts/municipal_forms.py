"""Verified Tel Aviv entry pages only. Never advance a form."""

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Adapter:
    name: str
    category: str
    start: str
    entry: str
    marker: str


SCOOTER_URL = "https://www5.tel-aviv.gov.il/TlvFormCollection/TlvAgds/AgdshRequest/Default.aspx"
PARKING = Adapter(
    "parking",
    "regular_parking_ticket",
    "https://parking.tel-aviv.gov.il/ParkingReports?reportType=cancel",
    "https://parking.tel-aviv.gov.il/report-generic/identification",
    "#dropdownidType",
)
SCOOTER = Adapter(
    "municipal_scooter", "scooter_ticket", SCOOTER_URL, SCOOTER_URL, "#cntBody_rdbRequestType1"
)
ADAPTERS = {"authority": PARKING, "municipal": SCOOTER}


def adapter_for(pkg: dict[str, Any]) -> Adapter:
    adapter = ADAPTERS[pkg["target"]]
    if (
        pkg.get("authority") != "tel_aviv"
        or pkg.get("category") != adapter.category
        or pkg.get("adapter") != adapter.name
        or pkg.get("start_url") != adapter.start
    ):
        raise ValueError("unsupported_route")
    return adapter


class EntrySession:
    def __init__(self, pkg: dict[str, Any]):
        self.adapter = adapter_for(pkg)
        self.values = {f["key"]: f["value"] for f in pkg["fields"]}
        self.confirm_id = pkg.get("notice_id_confirmed") is True
        self.category = pkg.get("filing_category")
        self.attempted: set[str] = set()
        self.filled: list[str] = []
        self.error = ""
        self.entered = False
        self.finished = False

    def put(self, frame: Any, key: str, selector: str, pattern: str) -> None:
        value = self.values.get(key)
        if not value or self.error:
            return
        if not re.fullmatch(pattern, value):
            self.error = "invalid_" + key
            return
        field = frame.locator(selector)
        if (
            frame.url != self.adapter.entry
            or field.count() != 1
            or not field.is_visible()
            or not field.is_editable()
        ):
            self.error = "selector_unverified"
            return
        current = field.input_value()
        if current and current != value:
            self.error = "conflicting_" + key
            return
        limit = field.evaluate("el => el.maxLength")
        if limit >= 0 and len(value.encode("utf-16-le")) // 2 > limit:
            self.error = f"text_limit:{limit}"
            return
        if not current and key not in self.attempted:
            self.attempted.add(key)
            field.fill(value, timeout=1500)
        if field.input_value() != value or not field.evaluate(
            "el => el.validity.valid && el.getAttribute('aria-invalid') !== 'true'"
        ):
            self.error = "validation_failed"
        elif key in self.attempted:
            self.filled.append(key)

    def scooter(self, frame: Any) -> None:
        choice = frame.locator('input#cntBody_rdbRequestType1[type=radio][value="1"]')
        if (
            self.category != "cancel_or_object"
            or choice.count() != 1
            or "בקשה לביטול דוח" not in choice.locator("..").inner_text()
        ):
            self.error = "selector_unverified"
            return
        if not re.fullmatch("[0-9]{1,11}", self.values.get("ticket_number", "")):
            self.error = "invalid_ticket_number"
            return
        report = frame.locator("input#cntBody_txtReportId[type=text]")
        if report.count() != 1 or not report.is_visible():
            self.error = "selector_unverified"
            return
        if report.input_value() not in ("", self.values["ticket_number"]):
            self.error = "conflicting_ticket_number"
            return
        if not choice.is_checked():
            if frame.locator("input[type=radio][id^=cntBody_rdbRequestType]:checked").count():
                self.error = "category_conflict"
                return
            if "filing_category" not in self.attempted:
                self.attempted.add("filing_category")
                label = frame.locator('label[for="cntBody_rdbRequestType1"]')
                if label.count() != 1 or "בקשה לביטול דוח" not in label.inner_text():
                    self.error = "selector_unverified"
                    return
                label.click(timeout=2500)
        if not choice.is_checked():
            self.error = "category_conflict"
            return
        if "filing_category" in self.attempted:
            self.filled.append("filing_category")
        self.put(frame, "ticket_number", "input#cntBody_txtReportId[type=text]", "[0-9]{1,11}")
        if self.confirm_id:
            self.put(frame, "id_number", "input#cntBody_txtIdNumber[type=text]", "[0-9]{9}")

    def parking(self, frame: Any) -> None:
        if not frame.get_by_text("בקשה לביטול דוח או השגה על החלטה להטיל קנס", exact=True).count():
            self.error = "selector_unverified"
            return
        if (
            frame.locator("select#dropdownidType option:checked").inner_text().strip()
            != "תעודת זהות"
        ):
            self.error = "manual_completion_required"
            return
        self.put(frame, "id_number", "input#idNumberControl[type=text]", "[0-9]{9}")
        contact = frame.locator("select#dropdowncontactType option:checked").inner_text().strip()
        if contact == "טלפון נייד":
            self.put(frame, "phone", "input#contactValueControl[type=tel]", "05[0-9]{8}")
        elif contact == "דואר אלקטרוני":
            self.put(frame, "email", "input#contactValueControl", r"[^@\s]+@[^@\s]+\.[^@\s]+")
        else:
            self.error = "selector_unverified"

    def inspect(self, frame: Any) -> str:
        if self.finished:
            return self.error or "manual_completion_required"
        if frame.url != self.adapter.entry or not frame.locator(self.adapter.marker).is_visible():
            if self.entered:
                self.finished = True
            return "selector_unverified"
        self.entered = True
        self.filled.clear()
        if self.adapter == SCOOTER:
            self.scooter(frame)
        else:
            self.parking(frame)
        self.finished = bool(self.error)
        return self.error or "authentication_required"
