"""Write the API response fixtures the mobile app's tests use, built from the real backend models.

Usage: ``python -m scripts.gen_mobile_contract_fixtures``. A backend test fails when the committed
files differ from what the current schemas produce, so a schema change cannot silently break the
mobile adapters.
"""

import json
from pathlib import Path
from typing import Any

from services.shared.schemas.appeal import AppealSummary
from services.shared.schemas.booking import BookingOut
from services.shared.schemas.public_lot import LotOut
from services.shared.schemas.search_v2 import SearchResponseV2
from services.shared.schemas.user import SavedLocationOut, SavedLotOut

FIXTURE_DIR = (
    Path(__file__).resolve().parent.parent / "frontend-mobile" / "src" / "api" / "__fixtures__"
)
OBSERVED = "2026-12-16T10:00:00Z"
GENERATED = "2026-12-16T10:00:30Z"


def _ranking() -> dict[str, Any]:
    return {
        "score": 0.8,
        "availability_score": 0.9,
        "price_score": 0.5,
        "drive_score": 0.5,
        "walk_score": 0.5,
        "distance_score": 0.9,
        "reasons": [],
        "missing": [],
        "limitations": [],
    }


def _lot(lot_id: str, name: str, **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "lot_id": lot_id,
        "name": name,
        "lat": 32.07,
        "lon": 34.78,
        "address": "Example Street 1",
        "driving": {"duration_seconds": 600, "status": "exact", "provider": "test"},
        "walking": {
            "duration_seconds": 240,
            "status": "exact",
            "provider": "test",
            "distance_meters": 310.0,
        },
        "price": {"status": "unavailable", "unavailable_reason": "tariff not verified"},
        "availability": {"tier": "UNKNOWN", "source": "none", "confidence": 0.0},
        "arrival_prediction": {},
        "distance_m": 350.0,
        "ranking": _ranking(),
    }
    return {**base, **overrides}


def search_v2_response() -> dict[str, Any]:
    verified_live = _lot(
        "lot-verified-live",
        "Verified live lot",
        price={
            "total_agorot": 3000,
            "status": "exact",
            "tariff_confidence": "verified",
            "billed_hours": 2,
        },
        availability={
            "tier": "AVAILABLE",
            "source": "live",
            "observed_at": OBSERVED,
            "freshness_minutes": 2.0,
            "confidence": 1.0,
        },
        current_occupancy={
            "status": "AVAILABLE",
            "source": "live",
            "observed_at": OBSERVED,
            "freshness_minutes": 2.0,
            "confidence": 1.0,
        },
    )
    estimated_stale = _lot(
        "lot-estimated-stale",
        "Estimated stale lot",
        price={
            "total_agorot": 4500,
            "status": "estimated",
            "tariff_confidence": "published_estimate",
        },
        availability={
            "tier": "LIMITED",
            "source": "live",
            "observed_at": OBSERVED,
            "is_stale": True,
            "freshness_minutes": 90.0,
            "confidence": 0.4,
        },
        walking={"duration_seconds": None, "status": "unavailable"},
        driving={"duration_seconds": None, "status": "unavailable"},
    )
    unknown_price = _lot("lot-unknown-price", "Unknown price lot")
    return SearchResponseV2.model_validate(
        {
            "recommendations": [verified_live, estimated_stale, unknown_price],
            "unknown_price_alternatives": [],
            "total_candidates": 3,
            "shortlisted": 3,
            "routing_active": True,
            "generated_at": GENERATED,
            "constraint_messages": [],
            "degradation_messages": [],
        }
    ).model_dump(mode="json")


def lot_out() -> dict[str, Any]:
    return LotOut.model_validate(
        {
            "id": "lot-verified-live",
            "name": "Verified live lot",
            "lat": 32.07,
            "lon": 34.78,
            "city": "tel_aviv",
            "status": "AVAILABLE",
            "source": "live",
            "freshness_minutes": 2.0,
            "observed_at": OBSERVED,
            "is_stale": False,
            "address": "Example Street 1",
            "capacity": 120,
            "confidence": 1.0,
            "free_spots": 35,
        }
    ).model_dump(mode="json")


def bookings_mine() -> list[dict[str, Any]]:
    def booking(
        n: int, status: str, payment: str, start: str, end: str, **extra: Any
    ) -> dict[str, Any]:
        return BookingOut.model_validate(
            {
                "id": f"00000000-0000-4000-8000-00000000000{n}",
                "listing_id": f"00000000-0000-4000-8000-0000000001{n:02d}",
                "start_at": start,
                "end_at": end,
                "status": status,
                "payment_status": payment,
                "nav_lat": 32.07,
                "nav_lon": 34.78,
                "total": "45.00",
                "created_at": "2026-12-01T08:00:00Z",
                **extra,
            }
        ).model_dump(mode="json")

    return [
        booking(1, "confirmed", "paid", "2026-12-20T06:00:00Z", "2026-12-20T14:00:00Z"),
        booking(
            2,
            "completed",
            "paid",
            "2026-11-20T06:00:00Z",
            "2026-11-20T14:00:00Z",
            booking_group_id="00000000-0000-4000-8000-0000000002ff",
        ),
        booking(3, "cancelled", "refunded", "2026-11-25T06:00:00Z", "2026-11-25T14:00:00Z"),
    ]


def appeals_list() -> list[dict[str, Any]]:
    def appeal(n: int, status: str, **fields: Any) -> dict[str, Any]:
        return AppealSummary.model_validate(
            {
                "id": f"00000000-0000-4000-8000-0000000003{n:02d}",
                "status": status,
                "ticket_number": None,
                "authority": None,
                "violation_date": None,
                "created_at": "2026-12-02T09:30:00Z",
                "submission_reference": None,
                **fields,
            }
        ).model_dump(mode="json")

    return [
        appeal(1, "uploaded"),
        appeal(
            2,
            "drafted",
            ticket_number="12345678",
            authority="tel_aviv",
            violation_date="2026-11-28",
        ),
        appeal(
            3,
            "submitted_by_user",
            ticket_number="87654321",
            authority="tel_aviv",
            violation_date="2026-10-01",
            submission_reference="REF-1",
        ),
    ]


def saved_lots() -> list[dict[str, Any]]:
    def saved(n: int, name: str, address: str | None, saved_at: str) -> dict[str, Any]:
        return SavedLotOut.model_validate(
            {
                "lot_id": f"lot-{n}",
                "name": name,
                "lat": 32.07 + n / 1000,
                "lon": 34.78,
                "address": address,
                "city": "tel_aviv",
                "saved_at": saved_at,
            }
        ).model_dump(mode="json")

    return [
        saved(2, "Saved lot two", "Example Street 2", "2026-12-10T09:00:00Z"),
        saved(1, "Saved lot one", None, "2026-12-01T09:00:00Z"),
    ]


def saved_places() -> list[dict[str, Any]]:
    def place(n: int, slot: str | None, name: str, address: str) -> dict[str, Any]:
        return SavedLocationOut.model_validate(
            {
                "id": f"00000000-0000-4000-8000-0000000004{n:02d}",
                "slot": slot,
                "name": name,
                "address": address,
                "lat": 32.07 + n / 100,
                "lon": 34.78,
            }
        ).model_dump(mode="json")

    return [
        place(1, "home", "My home", "Home Street 1"),
        place(2, "work", "My work", ""),
        place(3, None, "Gym", "Gym Street 3"),
    ]


def fixtures() -> dict[str, Any]:
    return {
        "search-v2.json": search_v2_response(),
        "lot-out.json": lot_out(),
        "bookings-mine.json": bookings_mine(),
        "appeals-list.json": appeals_list(),
        "saved-lots.json": saved_lots(),
        "saved-places.json": saved_places(),
    }


def render(payload: Any) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def main() -> None:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    for name, payload in fixtures().items():
        (FIXTURE_DIR / name).write_text(render(payload), encoding="utf-8")
        print(f"wrote {name}")


if __name__ == "__main__":
    main()
