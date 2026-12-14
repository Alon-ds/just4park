"""Host-only API: live per-spot occupancy for lots watched by a whole-lot camera."""

import time

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from services.cv_edge_service.spots import SpotMonitor
from services.shared.auth import require_role
from services.shared.errors import NOT_FOUND, AppError
from services.shared.models import User

router = APIRouter(prefix="/v1/cv/spots", tags=["cv-spots"])
require_host = require_role("host")

STALE_AFTER_S = 15.0


def get_monitors(request: Request) -> dict[str, SpotMonitor]:
    monitors: dict[str, SpotMonitor] = getattr(request.app.state, "spot_monitors", {})
    return monitors


class SpotLotOut(BaseModel):
    key: str
    name: str
    status: str  # live | stale | starting | error
    total: int
    occupied: int | None
    free: int | None
    occupancy_pct: float | None
    updated_at: float | None
    age_s: float | None
    video_time_s: float | None
    spots: list[bool]
    history: list[tuple[float, int]]
    error: str | None


def _out(m: SpotMonitor) -> SpotLotOut:
    snap = m.latest
    now = time.time()
    if snap is None:
        status = "error" if m.error else "starting"
        return SpotLotOut(
            key=m.lot.key, name=m.lot.name, status=status, total=len(m.spots), occupied=None, free=None,
            occupancy_pct=None, updated_at=None, age_s=None, video_time_s=None, spots=[], history=[], error=m.error,
        )
    age = now - snap.updated_at
    return SpotLotOut(
        key=m.lot.key,
        name=m.lot.name,
        status="stale" if age > STALE_AFTER_S else "live",
        total=snap.total,
        occupied=snap.occupied,
        free=snap.free,
        occupancy_pct=round(100 * snap.occupied / snap.total, 1) if snap.total else None,
        updated_at=snap.updated_at,
        age_s=round(age, 1),
        video_time_s=round(snap.video_time_s, 1),
        spots=snap.spots,
        history=list(m.history),
        error=m.error,
    )


def _monitor(key: str, monitors: dict[str, SpotMonitor]) -> SpotMonitor:
    m = monitors.get(key)
    if m is None:
        raise AppError(NOT_FOUND, "Lot not found", 404)
    return m


@router.get("/lots", response_model=list[SpotLotOut])
async def list_lots(
    _host: User = Depends(require_host), monitors: dict[str, SpotMonitor] = Depends(get_monitors)
) -> list[SpotLotOut]:
    return [_out(m) for m in monitors.values()]


@router.get("/lots/{key}", response_model=SpotLotOut)
async def get_lot(
    key: str, _host: User = Depends(require_host), monitors: dict[str, SpotMonitor] = Depends(get_monitors)
) -> SpotLotOut:
    return _out(_monitor(key, monitors))


@router.get("/lots/{key}/frame", response_class=Response)
async def lot_frame(
    key: str, _host: User = Depends(require_host), monitors: dict[str, SpotMonitor] = Depends(get_monitors)
) -> Response:
    snap = _monitor(key, monitors).latest
    if snap is None:
        raise AppError(NOT_FOUND, "No frame yet", 404)
    return Response(snap.jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
