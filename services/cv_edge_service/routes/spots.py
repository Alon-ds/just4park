"""Signed-in users: live per-spot occupancy for lots watched by a whole-lot camera.

The video stream is an ``<img>`` (MJPEG) which cannot send an Authorization header, so
the page first asks for a short-lived stream token scoped to one lot and passes it in
the query string. The token is useless for any other API.
"""

import hashlib
import hmac
import time
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from jose import JWTError, jwt
from pydantic import BaseModel

from services.cv_edge_service.spots import SpotMonitor, mjpeg_frames
from services.shared.auth import ALGORITHM, _secret, get_current_user, require_internal_key
from services.shared.errors import FORBIDDEN, NOT_FOUND, AppError
from services.shared.models import User

router = APIRouter(prefix="/v1/cv/spots", tags=["cv-spots"])
require_host = get_current_user  # any signed-in user (kept under this name for test overrides)
STREAM_TOKEN_TTL = timedelta(minutes=10)
STREAM_AUDIENCE = "spots-stream"


def _stream_key() -> str:
    # Derived key: a stream token never verifies as a login token (and vice versa).
    return hmac.new(_secret().encode(), b"just4park-spots-stream-v1", hashlib.sha256).hexdigest()


def make_stream_token(lot_key: str) -> str:
    now = datetime.now(UTC)
    claims = {"aud": STREAM_AUDIENCE, "lot": lot_key, "iat": now, "exp": now + STREAM_TOKEN_TTL}
    return jwt.encode(claims, _stream_key(), algorithm=ALGORITHM)


def check_stream_token(token: str, lot_key: str) -> None:
    try:
        claims = jwt.decode(
            token,
            _stream_key(),
            algorithms=[ALGORITHM],
            audience=STREAM_AUDIENCE,
            options={"require_exp": True},
        )
    except JWTError as exc:
        raise AppError(FORBIDDEN, "Stream token is invalid or expired", 403) from exc
    if claims.get("lot") != lot_key:
        raise AppError(FORBIDDEN, "Stream token is not valid for this lot", 403)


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
            key=m.lot.key,
            name=m.lot.name,
            status=status,
            total=len(m.spots),
            occupied=None,
            free=None,
            occupancy_pct=None,
            updated_at=None,
            age_s=None,
            video_time_s=None,
            spots=[],
            history=[],
            error=m.error,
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


class SpotCountsOut(BaseModel):
    key: str
    status: str
    total: int
    free: int | None
    updated_at: float | None


@router.get(
    "/counts", response_model=list[SpotCountsOut], dependencies=[Depends(require_internal_key)]
)
async def list_counts(
    monitors: dict[str, SpotMonitor] = Depends(get_monitors),
) -> list[SpotCountsOut]:
    """The same counts as ``/lots`` for other services (public-lots-service demo lot)."""
    return [SpotCountsOut.model_validate(_out(m), from_attributes=True) for m in monitors.values()]


@router.get("/lots/{key}", response_model=SpotLotOut)
async def get_lot(
    key: str,
    _host: User = Depends(require_host),
    monitors: dict[str, SpotMonitor] = Depends(get_monitors),
) -> SpotLotOut:
    return _out(_monitor(key, monitors))


@router.get("/lots/{key}/frame", response_class=Response)
async def lot_frame(
    key: str,
    _host: User = Depends(require_host),
    monitors: dict[str, SpotMonitor] = Depends(get_monitors),
) -> Response:
    snap = _monitor(key, monitors).latest
    if snap is None:
        raise AppError(NOT_FOUND, "No frame yet", 404)
    return Response(snap.jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


class StreamTokenOut(BaseModel):
    token: str
    expires_in_s: int


@router.post("/lots/{key}/stream-token", response_model=StreamTokenOut)
async def stream_token(
    key: str,
    _user: User = Depends(require_host),
    monitors: dict[str, SpotMonitor] = Depends(get_monitors),
) -> StreamTokenOut:
    _monitor(key, monitors)
    return StreamTokenOut(
        token=make_stream_token(key), expires_in_s=int(STREAM_TOKEN_TTL.total_seconds())
    )


@router.get("/lots/{key}/stream")
async def lot_stream(
    key: str,
    t: str = Query(min_length=10, max_length=2048),
    monitors: dict[str, SpotMonitor] = Depends(get_monitors),
) -> StreamingResponse:
    check_stream_token(t, key)
    monitor = _monitor(key, monitors)
    return StreamingResponse(
        mjpeg_frames(monitor),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
