from datetime import date
from types import SimpleNamespace

from services.public_lots_service.services.tariff_repository import _select_current_tariff


def _record(source_name: str, source_url: str, amount: int) -> SimpleNamespace:
    return SimpleNamespace(
        source_name=source_name,
        source_url=source_url,
        verification_status="verified",
        effective_from=date(2026, 1, 1),
        effective_until=None,
        version=1,
        rules=[{"type": "fixed_entry", "amount_agorot": amount, "valid_minutes": 1440}],
        discount_conditions=[],
    )


def test_verified_gis_tariff_has_precedence_over_conflicting_operator_source() -> None:
    gis = _record(
        "Tel Aviv GIS layer 970",
        "https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970",
        2400,
    )
    operator = _record(
        "Official operator page",
        "https://www.ahuzot.co.il/parking/parkingdetails/?id=16",
        3600,
    )

    selected = _select_current_tariff([operator, gis], date(2026, 12, 9))

    assert selected is gis


def test_conflicting_verified_gis_sources_still_fail_closed() -> None:
    gis_current = _record(
        "Tel Aviv GIS layer 970",
        "https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/970",
        2400,
    )
    gis_second = _record(
        "Tel Aviv GIS layer 972",
        "https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer/972",
        3000,
    )

    assert _select_current_tariff([gis_current, gis_second], date(2026, 12, 9)) is None
