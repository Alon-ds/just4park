"""Per-spot occupancy: mask parsing, classification wiring, live monitor and API status."""

import asyncio
from pathlib import Path

import pytest

from services.cv_edge_service.spots import (
    LotConfig,
    SpotClassifier,
    SpotMonitor,
    discover_lots,
    spots_from_mask,
)

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")


class BrightIsOccupied:
    """Stands in for the SVM: a crop is 'occupied' (label 1) when it is mostly bright."""

    def predict(self, rows):  # type: ignore[no-untyped-def]
        return (np.asarray(rows).mean(axis=1) > 0.5).astype(int)


def _mask() -> "np.ndarray":
    m = np.zeros((48, 64), dtype=np.uint8)
    m[4:20, 4:28] = 255  # spot A (top-left)
    m[4:20, 36:60] = 255  # spot B (top-right)
    m[28:44, 4:28] = 255  # spot C
    return m


def _lot(tmp_path: Path) -> Path:
    lot = tmp_path / "lot-a"
    lot.mkdir()
    cv2.imwrite(str(lot / "mask.png"), _mask())
    writer = cv2.VideoWriter(
        str(lot / "video.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (64, 48)
    )
    for _ in range(10):
        img = np.zeros((48, 64, 3), dtype=np.uint8)
        img[4:20, 4:28] = 255  # only spot A has a "car"
        writer.write(img)
    writer.release()
    return lot


def test_spots_from_mask_orders_top_left_first() -> None:
    spots = spots_from_mask(_mask())
    assert [(s.x, s.y) for s in spots] == [(4, 4), (36, 4), (4, 28)]


def test_classifier_reports_each_spot() -> None:
    frame = np.zeros((48, 64, 3), dtype=np.uint8)
    frame[4:20, 4:28] = 255
    occ = SpotClassifier(BrightIsOccupied()).occupied(frame, spots_from_mask(_mask()))
    assert occ == [True, False, False]


def test_discover_lots_needs_video_and_mask(tmp_path: Path) -> None:
    _lot(tmp_path)
    (tmp_path / "incomplete").mkdir()
    assert [lot.key for lot in discover_lots(tmp_path)] == ["lot-a"]


async def test_monitor_produces_live_snapshot(tmp_path: Path) -> None:
    lot = _lot(tmp_path)
    m = SpotMonitor(
        LotConfig("lot-a", "A", lot / "video.mp4", lot / "mask.png"),
        SpotClassifier(BrightIsOccupied()),
        interval_s=0.05,
    )
    m.start()
    for _ in range(100):
        if m.latest is not None:
            break
        await asyncio.sleep(0.05)
    await m.stop()
    assert m.error is None
    snap = m.latest
    assert snap is not None
    assert (snap.occupied, snap.free, snap.total) == (1, 2, 3)
    assert snap.jpeg[:2] == b"\xff\xd8"


def test_api_marks_old_snapshot_stale(tmp_path: Path) -> None:
    from services.cv_edge_service.routes.spots import STALE_AFTER_S, _out
    from services.cv_edge_service.spots import Snapshot

    lot = _lot(tmp_path)
    m = SpotMonitor(
        LotConfig("lot-a", "A", lot / "video.mp4", lot / "mask.png"),
        SpotClassifier(BrightIsOccupied()),
    )
    assert _out(m).status == "starting"
    import time

    m.latest = Snapshot(1, 2, 3, [True, False, False], 0.0, time.time() - STALE_AFTER_S - 1, b"")
    out = _out(m)
    assert out.status == "stale"
    assert out.occupancy_pct == 33.3


def test_classifier_uses_model_crop_size() -> None:
    class Recorder(BrightIsOccupied):
        crop_size = (12, 24)

        def predict(self, rows):  # type: ignore[no-untyped-def]
            self.width = np.asarray(rows).shape[1]
            return super().predict(rows)

    model = Recorder()
    frame = np.zeros((48, 64, 3), dtype=np.uint8)
    SpotClassifier(model).occupied(frame, spots_from_mask(_mask()))
    assert model.width == 12 * 24 * 3


def test_stabilizer_undoes_a_shift() -> None:
    from services.cv_edge_service.spots import Stabilizer

    rng = np.random.default_rng(1)
    ref = np.full((480, 640, 3), 90, dtype=np.uint8)
    for _ in range(40):  # big blobs survive the quarter-size alignment
        x, y = int(rng.integers(0, 600)), int(rng.integers(0, 440))
        cv2.rectangle(
            ref, (x, y), (x + 40, y + 30), tuple(int(c) for c in rng.integers(0, 255, 3)), -1
        )
    ref = cv2.GaussianBlur(ref, (0, 0), 2)
    moved = np.roll(ref, (8, -12), axis=(0, 1))
    fixed = Stabilizer(ref)(moved)
    inner = (slice(60, 420), slice(60, 580))
    assert (
        np.abs(fixed[inner].astype(int) - ref[inner].astype(int)).mean()
        < np.abs(moved[inner].astype(int) - ref[inner].astype(int)).mean() / 3
    )


def test_stream_token_is_scoped_and_not_a_login_token(monkeypatch: pytest.MonkeyPatch) -> None:
    from services.cv_edge_service.routes import spots as routes
    from services.shared.auth import verify_jwt
    from services.shared.errors import AppError

    monkeypatch.setattr(routes, "_secret", lambda: "x" * 40)
    tok = routes.make_stream_token("lot-a")
    routes.check_stream_token(tok, "lot-a")
    with pytest.raises(AppError):
        routes.check_stream_token(tok, "lot-b")
    with pytest.raises(AppError):
        routes.check_stream_token("not.a.token", "lot-a")
    import services.shared.auth as auth

    monkeypatch.setattr(auth, "_secret", lambda: "x" * 40)
    with pytest.raises(AppError):
        verify_jwt(tok)  # signed with a derived key: rejected as a bearer token


def test_mjpeg_stream_yields_jpeg_parts(tmp_path: Path) -> None:
    from services.cv_edge_service.spots import mjpeg_frames

    lot = _lot(tmp_path)
    m = SpotMonitor(
        LotConfig("lot-a", "A", lot / "video.mp4", lot / "mask.png"),
        SpotClassifier(BrightIsOccupied()),
    )
    m.spots = spots_from_mask(_mask())
    from services.cv_edge_service.spots import Snapshot

    m.latest = Snapshot(1, 2, 3, [True, False, False], 0.0, 0.0, b"")
    gen = mjpeg_frames(m, fps=100)
    part = next(gen)
    gen.close()
    assert part.startswith(b"--frame\r\nContent-Type: image/jpeg")
    assert b"\xff\xd8" in part


def test_numpy_svc_export_matches_sklearn(tmp_path: Path) -> None:
    svm = pytest.importorskip("sklearn.svm")
    from services.cv_edge_service.spots import NumpyRbfSvc, export_svc, load_model

    rng = np.random.default_rng(0)
    x = rng.random((200, 12)).astype(np.float32)
    y = (x[:, 0] + x[:, 1] > 1).astype(int)
    model = svm.SVC(C=10, gamma="scale").fit(x, y)
    model.crop_size = (2, 2)
    export_svc(model, tmp_path / "model.npz")
    loaded = load_model(tmp_path / "model.npz")
    assert isinstance(loaded, NumpyRbfSvc) and loaded.crop_size == (2, 2)
    probe = rng.random((500, 12)).astype(np.float32)
    assert (loaded.predict(probe) == model.predict(probe)).all()


async def test_counts_for_other_services_need_the_internal_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import time

    import httpx

    from services.cv_edge_service.main import app
    from services.cv_edge_service.routes.spots import get_monitors
    from services.cv_edge_service.spots import Snapshot
    from services.shared.config import settings

    m = SpotMonitor(
        LotConfig("lot-a", "A", Path("video.mp4"), Path("mask.png")),
        SpotClassifier(BrightIsOccupied()),
    )
    updated = time.time()
    m.latest = Snapshot(1, 2, 3, [True, False, False], 0.0, updated, b"")
    monkeypatch.setattr(settings, "INTERNAL_API_KEY", "edge-key")
    monkeypatch.setitem(app.dependency_overrides, get_monitors, lambda: {"lot-a": m})
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://cv") as client:
        url = "/v1/cv/spots/counts"
        assert (await client.get(url)).status_code == 401
        assert (await client.get(url, headers={"X-Internal-Key": "wrong"})).status_code == 401
        r = await client.get(url, headers={"X-Internal-Key": "edge-key"})
    assert r.status_code == 200
    assert r.json() == [
        {"key": "lot-a", "status": "live", "total": 3, "free": 2, "updated_at": updated}
    ]
