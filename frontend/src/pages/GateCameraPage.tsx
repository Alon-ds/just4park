import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent, MouseEvent } from "react";
import { errorCode, errorMessage } from "../api/client";
import { cvApi, lotsApi } from "../api/services";
import { useAuth } from "../auth/AuthProvider";
import { errorCodes, he } from "../i18n/he";
import { TEL_AVIV_CENTER } from "../lib/places";
import type { CvRun, CvVideo, GateCount, GateLineDraft, Lot } from "../types";

/** How often (ms) the running count is polled. */
const POLL_MS = 700;
/** The gate line first drawn on the preview: a horizontal line across the lower middle. */
const DEFAULT_LINE: GateLineDraft = { x1: 0.05, y1: 0.55, x2: 0.95, y2: 0.55, invert: false };
/** Width of the SVG overlay coordinate system. */
const VIEW_W = 1000;

/** Formats seconds as mm:ss. */
function mmss(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

/** Entry direction: from the line's right-hand side to its left-hand side (see gate.py). */
/** Computes the gate line's end points and the arrow that shows which direction counts as entering. */
function entryArrow(line: GateLineDraft, aspect: number) {
  const ax = line.x1 * VIEW_W;
  const ay = line.y1 * VIEW_W * aspect;
  const bx = line.x2 * VIEW_W;
  const by = line.y2 * VIEW_W * aspect;
  // The side test runs in normalised coordinates, so take the normal there, then scale.
  let nx = line.y2 - line.y1;
  let ny = -(line.x2 - line.x1);
  if (line.invert) {
    nx = -nx;
    ny = -ny;
  }
  const px = nx * VIEW_W;
  const py = ny * VIEW_W * aspect;
  const len = Math.hypot(px, py) || 1;
  const L = 90;
  const mx = (ax + bx) / 2;
  const my = (ay + by) / 2;
  return { ax, ay, bx, by, sx: mx - (px / len) * L, sy: my - (py / len) * L, ex: mx + (px / len) * L, ey: my + (py / len) * L };
}

/** Turns a Blob into an object URL for use in an image, and releases it when the Blob changes or the component unmounts. */
function useObjectUrl(blob: Blob | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!blob) {
      setUrl(null);
      return;
    }
    const u = URL.createObjectURL(blob);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [blob]);
  return url;
}

/**
 * Host tool for camera-based gate counting: pick a lot and set its capacity, upload a video, draw
 * the gate line, start a run and watch the live count and annotated frames.
 */
export function GateCameraPage() {
  const { hasRole } = useAuth();
  const [lots, setLots] = useState<Lot[]>([]);
  const [lotsError, setLotsError] = useState<string | null>(null);
  const [lotId, setLotId] = useState("");
  const [capacity, setCapacity] = useState("100");
  const [occupied, setOccupied] = useState("0");
  const [count, setCount] = useState<GateCount | null>(null);
  const [gateError, setGateError] = useState<string | null>(null);
  const [gateBusy, setGateBusy] = useState(false);

  const [videos, setVideos] = useState<CvVideo[]>([]);
  const [videoId, setVideoId] = useState("");
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [videoError, setVideoError] = useState<string | null>(null);
  const [preview, setPreview] = useState<Blob | null>(null);
  const [aspect, setAspect] = useState(9 / 16);
  const [line, setLine] = useState<GateLineDraft>(DEFAULT_LINE);
  const [pendingPoint, setPendingPoint] = useState<{ x: number; y: number } | null>(null);

  const [run, setRun] = useState<CvRun | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [frame, setFrame] = useState<Blob | null>(null);
  const timer = useRef<number | null>(null);

  const previewUrl = useObjectUrl(preview);
  const frameUrl = useObjectUrl(frame);

  useEffect(() => {
    lotsApi
      .search({ lat: TEL_AVIV_CENTER[0], lon: TEL_AVIV_CENTER[1], radius_m: 5000 })
      .then((r) => setLots([...r.lots].sort((a, b) => a.name.localeCompare(b.name, "he"))))
      .catch((e) => setLotsError(`${he.camera.lotsFailed} ${errorMessage(e)}`));
  }, []);

  /** Loads the uploaded videos and selects one (the given id, or the first). */
  const loadVideos = useCallback(async (select?: string) => {
    try {
      const list = await cvApi.listVideos();
      setVideos(list);
      setVideoId((cur) => select ?? (cur || list[0]?.id || ""));
    } catch (e) {
      setVideoError(errorMessage(e));
    }
  }, []);

  useEffect(() => {
    void loadVideos();
  }, [loadVideos]);

  useEffect(() => {
    setPreview(null);
    if (!videoId) return;
    cvApi
      .preview(videoId)
      .then(setPreview)
      .catch(() => setVideoError(he.camera.previewFailed));
  }, [videoId]);

  // Show the lot's current count when one is picked.
  useEffect(() => {
    setCount(null);
    setGateError(null);
    if (!lotId) return;
    lotsApi
      .get(lotId)
      .then((lot) => {
        if (lot.capacity != null && lot.free_spots != null) {
          setCount({
            lot_id: lot.id,
            capacity: lot.capacity,
            occupied: lot.capacity - lot.free_spots,
            free_spots: lot.free_spots,
            status: lot.status,
            applied: true,
          });
          setCapacity(String(lot.capacity));
          setOccupied(String(lot.capacity - lot.free_spots));
        }
      })
      .catch(() => undefined);
  }, [lotId]);

  /** Stops the status polling timer. */
  const stopPolling = useCallback(() => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
  }, []);

  /** Reads the run's status and latest frame, and schedules the next poll while it is running. */
  const poll = useCallback(
    async (id: string) => {
      try {
        const [r, f] = await Promise.all([cvApi.getRun(id), cvApi.runFrame(id).catch(() => null)]);
        setRun(r);
        if (f) setFrame(f);
        if (r.occupancy) setCount(r.occupancy);
        if (r.status === "running") timer.current = window.setTimeout(() => void poll(id), POLL_MS);
        else if (r.status === "failed") setRunError(errorCodes[r.error ?? ""] ?? he.camera.runStatus.failed);
      } catch (e) {
        setRunError(errorMessage(e));
      }
    },
    [],
  );

  useEffect(() => stopPolling, [stopPolling]);

  if (!hasRole("host")) {
    return (
      <section className="card narrow">
        <p>{he.host.needHost}</p>
      </section>
    );
  }

  /** Turns on gate counting for the chosen lot with the given capacity and starting occupancy. */
  async function enableGate() {
    setGateBusy(true);
    setGateError(null);
    try {
      setCount(await lotsApi.configureGate(lotId, { capacity: Number(capacity), occupied: Number(occupied) }));
    } catch (e) {
      setGateError(errorMessage(e));
    } finally {
      setGateBusy(false);
    }
  }

  /** Uploads the chosen video with a progress percentage, then selects it. */
  async function onUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setVideoError(null);
    setUploadPct(0);
    try {
      const v = await cvApi.uploadVideo(file, (f) => setUploadPct(Math.round(f * 100)));
      await loadVideos(v.id);
      setLine(DEFAULT_LINE);
    } catch (err) {
      setVideoError(errorMessage(err));
    } finally {
      setUploadPct(null);
    }
  }

  /** Draws the gate line: the first click sets one end, the second click sets the other. */
  function onPreviewClick(e: MouseEvent<SVGSVGElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    const y = Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height));
    if (!pendingPoint) {
      setPendingPoint({ x, y });
      return;
    }
    if (Math.hypot(x - pendingPoint.x, y - pendingPoint.y) < 0.02) return;
    setLine({ x1: pendingPoint.x, y1: pendingPoint.y, x2: x, y2: y, invert: line.invert });
    setPendingPoint(null);
  }

  /** Starts counting vehicles on the video, in real time, and begins polling. */
  async function startRun() {
    stopPolling();
    setRunError(null);
    setFrame(null);
    try {
      const r = await cvApi.startRun({ video_id: videoId, lot_id: lotId, line, realtime: true });
      setRun(r);
      timer.current = window.setTimeout(() => void poll(r.id), POLL_MS);
    } catch (e) {
      setRunError(errorCode(e) ? errorMessage(e) : `${he.camera.runStatus.failed} ${errorMessage(e)}`);
    }
  }

  /** Stops the running count. */
  async function stopRun() {
    if (run) await cvApi.stopRun(run.id).catch(() => undefined);
  }

  const running = run?.status === "running";
  const ready = Boolean(lotId && count && videoId);
  const arrow = entryArrow(line, aspect);
  const viewH = VIEW_W * aspect;

  return (
    <div className="stack">
      <section className="card stack">
        <h1>{he.camera.title}</h1>
        <p>{he.camera.intro}</p>
        <p className="muted small">{he.camera.privacy}</p>
      </section>

      <section className="card stack">
        <h2>{he.camera.lotStep}</h2>
        {lotsError && (
          <p className="error" role="alert">
            {lotsError}
          </p>
        )}
        <label>
          {he.camera.lot}
          <select value={lotId} onChange={(e) => setLotId(e.target.value)} disabled={running}>
            <option value="">{he.camera.pickLot}</option>
            {lots.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </select>
        </label>
        <div className="window-row">
          <label>
            {he.camera.capacity}
            <input type="number" min="1" max="10000" value={capacity} onChange={(e) => setCapacity(e.target.value)} />
          </label>
          <label>
            {he.camera.occupied}
            <input type="number" min="0" max={capacity} value={occupied} onChange={(e) => setOccupied(e.target.value)} />
          </label>
          <button type="button" disabled={!lotId || gateBusy || running} onClick={() => void enableGate()}>
            {he.camera.enable}
          </button>
        </div>
        {gateError && (
          <p className="error" role="alert">
            {gateError}
          </p>
        )}
        {count && !running && (
          <p className="success" role="status">
            {he.camera.enabled(count.free_spots, count.capacity)}
          </p>
        )}
      </section>

      <section className="card stack">
        <h2>{he.camera.videoStep}</h2>
        {videos.length === 0 && <p className="muted">{he.camera.noVideos}</p>}
        <div className="stack">
          {videos.map((v) => (
            <label className="inline" key={v.id}>
              <input
                type="radio"
                name="video"
                checked={videoId === v.id}
                disabled={running}
                onChange={() => {
                  setVideoId(v.id);
                  setLine(DEFAULT_LINE);
                }}
              />
              <span dir="auto">{v.filename}</span>
              <span className="muted small">{he.camera.seconds(v.duration_s)}</span>
              {v.is_sample && <span className="badge sample">{he.camera.sample}</span>}
            </label>
          ))}
        </div>
        <label>
          {uploadPct === null ? he.camera.upload : he.camera.uploading(uploadPct)}
          <input type="file" accept="video/*" disabled={uploadPct !== null || running} onChange={(e) => void onUpload(e)} />
        </label>
        {videoError && (
          <p className="error" role="alert">
            {videoError}
          </p>
        )}
      </section>

      {previewUrl && !running && (
        <section className="card stack">
          <h2>{he.camera.lineStep}</h2>
          <p className="muted small">{he.camera.lineHint}</p>
          <div className="gate-frame">
            <img
              src={previewUrl}
              alt=""
              onLoad={(e) => {
                const img = e.currentTarget;
                if (img.naturalWidth) setAspect(img.naturalHeight / img.naturalWidth);
              }}
            />
            <svg
              viewBox={`0 0 ${VIEW_W} ${viewH}`}
              preserveAspectRatio="none"
              onClick={onPreviewClick}
              data-testid="gate-line-editor"
              role="img"
              aria-label={he.camera.lineStep}
            >
              <defs>
                <marker id="arrowhead" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto">
                  <path d="M0,0 L8,4 L0,8 z" fill="#22c55e" />
                </marker>
              </defs>
              <line x1={arrow.ax} y1={arrow.ay} x2={arrow.bx} y2={arrow.by} stroke="#facc15" strokeWidth="8" />
              <line x1={arrow.sx} y1={arrow.sy} x2={arrow.ex} y2={arrow.ey} stroke="#22c55e" strokeWidth="8" markerEnd="url(#arrowhead)" />
              {pendingPoint && <circle cx={pendingPoint.x * VIEW_W} cy={pendingPoint.y * viewH} r="14" fill="#facc15" />}
            </svg>
          </div>
          <div className="row">
            <button type="button" className="secondary" onClick={() => setLine((l) => ({ ...l, invert: !l.invert }))}>
              {he.camera.flip}
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setLine(DEFAULT_LINE);
                setPendingPoint(null);
              }}
            >
              {he.camera.resetLine}
            </button>
          </div>
        </section>
      )}

      <section className="card stack" aria-live="polite">
        {!ready && <p className="muted">{he.camera.needLotAndVideo}</p>}
        <div className="row">
          {running ? (
            <button type="button" className="danger" onClick={() => void stopRun()}>
              {he.camera.stop}
            </button>
          ) : (
            <button type="button" disabled={!ready} onClick={() => void startRun()}>
              {run ? he.camera.runAgain : he.camera.run}
            </button>
          )}
          {run && <span className="muted">{he.camera.runStatus[run.status]}</span>}
        </div>
        {runError && (
          <p className="error" role="alert">
            {runError}
          </p>
        )}

        {run && (
          <>
            <div className="gate-stats">
              <div className="gate-free" data-testid="free-spots">
                <span className="big">{count?.free_spots ?? "-"}</span>
                <span>
                  {he.camera.free} {count ? he.camera.of(count.capacity) : ""}
                </span>
                {count && <span className={`badge status-${count.status}`}>{he.status[count.status]}</span>}
              </div>
              <div>
                <span className="big">{run.entered}</span> {he.camera.entered}
              </div>
              <div>
                <span className="big">{run.exited}</span> {he.camera.exited}
              </div>
            </div>
            {run.frames_total > 0 && (
              <>
                <progress max={run.frames_total} value={run.frames_done} />
                <p className="muted small">
                  {he.camera.progress(run.frames_done, run.frames_total)} · {mmss(run.video_time_s)}
                </p>
              </>
            )}
            {frameUrl && (
              <div className="gate-frame">
                <img src={frameUrl} alt={he.camera.liveFrame} />
              </div>
            )}
            <h3>{he.camera.events}</h3>
            {run.events.length === 0 ? (
              <p className="muted small">{he.camera.noEvents}</p>
            ) : (
              <ul className="plain" data-testid="gate-events">
                {run.events.map((ev, i) => (
                  <li key={`${ev.at}-${i}`}>
                    {he.camera.eventLine(
                      ev.type === "entered" ? he.camera.eventEntered : he.camera.eventExited,
                      mmss(ev.video_time_s),
                      ev.free_spots,
                    )}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </section>
    </div>
  );
}
