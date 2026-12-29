import { useCallback, useEffect, useRef, useState } from "react";
import { API, getToken } from "../api/client";
import { he } from "../i18n/he";
import type { SpotLot } from "../types";

/** How often (ms) the lots list is refreshed. */
const POLL_MS = 2000;
/** How often (ms) the video stream token is renewed. */
const TOKEN_REFRESH_MS = 8 * 60 * 1000; // stream tokens live 10 minutes
/** The pre-recorded demo clip. */
const RECORDED_VIDEO = "/lot-demo/lot-demo.mp4";
/** The free and occupied counts over the demo clip. */
const RECORDED_TIMELINE = "/lot-demo/lot-demo.json";

/** Plain fetch with the session token: a 401 here must not log the user out of the site. */
async function cvFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  if (!token) throw new Error("no session");
  const res = await fetch(`${API.cv}${path}`, { ...init, headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

/** Counts over time for the recorded clip. */
interface RecordedTimeline {
  total: number;
  timeline: [number, number, number][]; // [video seconds, free, occupied]
}

/** Pre-rendered clip of the same lot and model, used when the live CV service is unavailable. */
function RecordedLot() {
  const [data, setData] = useState<RecordedTimeline | null>(null);
  const [row, setRow] = useState<[number, number, number] | null>(null);
  const video = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    fetch(RECORDED_TIMELINE)
      .then((r) => (r.ok ? (r.json() as Promise<RecordedTimeline>) : null))
      .then(setData)
      .catch(() => setData(null));
  }, []);

  function onTime() {
    const t = video.current?.currentTime ?? 0;
    const tl = data?.timeline ?? [];
    let cur = tl[0] ?? null;
    for (const r of tl) {
      if (r[0] <= t) cur = r;
      else break;
    }
    setRow(cur);
  }

  const total = data?.total ?? 0;
  const free = row?.[1] ?? data?.timeline[0]?.[1] ?? null;
  const occupied = row?.[2] ?? data?.timeline[0]?.[2] ?? null;
  return (
    <section className="card stack" aria-live="polite">
      <div className="spots-head">
        <h2>{he.spots.recordedName}</h2>
        <span className="badge spots-starting">{he.spots.recordedBadge}</span>
      </div>
      {free !== null && occupied !== null && total > 0 && (
        <div className="spots-stats">
          <div>
            <strong data-testid="spots-free">{free}</strong>
            <span>{he.spots.free}</span>
          </div>
          <div>
            <strong data-testid="spots-occupied">{occupied}</strong>
            <span>{he.spots.occupied}</span>
          </div>
          <div>
            <strong>{total}</strong>
            <span>{he.spots.total}</span>
          </div>
          <div>
            <strong>{Math.round((1000 * occupied) / total) / 10}%</strong>
            <span>{he.spots.pct}</span>
          </div>
        </div>
      )}
      <div className="gate-frame spots-frame">
        <video
          ref={video}
          src={RECORDED_VIDEO}
          autoPlay
          muted
          loop
          playsInline
          controls
          onTimeUpdate={onTime}
          aria-label={he.spots.frameAlt}
        />
      </div>
      <p className="muted small">
        {he.spots.legend} · {he.spots.recordedNote}
      </p>
    </section>
  );
}

/** Occupied-spots history as a tiny inline sparkline. */
/** A small line chart of a value over time. Renders nothing for fewer than two points. */
function Sparkline({ points, max }: { points: [number, number][]; max: number }) {
  if (points.length < 2 || max <= 0) return null;
  const w = 300;
  const h = 48;
  const t0 = points[0][0];
  const span = points[points.length - 1][0] - t0 || 1;
  const d = points
    .map(([t, v], i) => `${i ? "L" : "M"}${(((t - t0) / span) * w).toFixed(1)},${(h - (v / max) * h).toFixed(1)}`)
    .join(" ");
  return (
    <svg className="spots-spark" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" role="img" aria-label={he.spots.history}>
      <path d={d} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** Live video of the lot (MJPEG) with free spaces in green and occupied ones in red. */
function LotVideo({ lotKey }: { lotKey: string }) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    async function refresh() {
      try {
        const { token } = await cvFetch<{ token: string }>(
          `/v1/cv/spots/lots/${encodeURIComponent(lotKey)}/stream-token`,
          { method: "POST" },
        );
        if (alive) {
          setFailed(false);
          setSrc(`${API.cv}/v1/cv/spots/lots/${encodeURIComponent(lotKey)}/stream?t=${encodeURIComponent(token)}`);
        }
      } catch {
        if (alive) setFailed(true);
      }
    }
    void refresh();
    const id = window.setInterval(() => void refresh(), TOKEN_REFRESH_MS);
    return () => {
      alive = false;
      window.clearInterval(id);
      setSrc(null); // closes the stream
    };
  }, [lotKey]);

  if (failed) return <p className="muted">{he.spots.videoFailed}</p>;
  if (!src) return <p className="muted">{he.spots.starting}</p>;
  return (
    <div className="gate-frame spots-frame">
      <img src={src} alt={he.spots.frameAlt} onError={() => setFailed(true)} />
    </div>
  );
}

/** Public lot demo: live per-spot occupancy with a video stream, or a recorded clip when the live service is down. */
export function ParkingSpotsPage() {
  const [lots, setLots] = useState<SpotLot[] | null>(null);
  const [key, setKey] = useState("");
  const [liveDown, setLiveDown] = useState(false);

  /** Loads the camera lots and selects the first one if none is selected. */
  const poll = useCallback(async () => {
    try {
      const all = await cvFetch<SpotLot[]>("/v1/cv/spots/lots");
      setLots(all);
      setLiveDown(all.length === 0);
      if (!key && all[0]) setKey(all[0].key);
    } catch {
      setLiveDown(true);
    }
  }, [key]);

  useEffect(() => {
    void poll();
    const id = window.setInterval(() => void poll(), POLL_MS);
    return () => window.clearInterval(id);
  }, [poll]);

  const lot = lots?.find((l) => l.key === key) ?? null;

  return (
    <div className="stack">
      <section className="card stack">
        <h1>{he.spots.title}</h1>
        <p>{he.spots.intro}</p>
        <p className="muted small">{he.spots.privacy}</p>
      </section>

      {liveDown && !lot && <RecordedLot />}

      {lots !== null && lots.length > 1 && (
        <section className="card">
          <label>
            {he.spots.lot}
            <select value={key} onChange={(e) => setKey(e.target.value)}>
              {lots.map((l) => (
                <option key={l.key} value={l.key}>
                  {l.name}
                </option>
              ))}
            </select>
          </label>
        </section>
      )}

      {lot && (
        <section className="card stack" aria-live="polite">
          <div className="spots-head">
            <h2>{lot.name}</h2>
            <span className={`badge spots-${lot.status}`}>{he.spots.status[lot.status]}</span>
          </div>
          {lot.occupied === null ? (
            <p className="muted">{lot.status === "error" ? `${he.spots.error} ${lot.error ?? ""}` : he.spots.starting}</p>
          ) : (
            <>
              <div className="spots-stats">
                <div>
                  <strong data-testid="spots-free">{lot.free}</strong>
                  <span>{he.spots.free}</span>
                </div>
                <div>
                  <strong data-testid="spots-occupied">{lot.occupied}</strong>
                  <span>{he.spots.occupied}</span>
                </div>
                <div>
                  <strong>{lot.total}</strong>
                  <span>{he.spots.total}</span>
                </div>
                <div>
                  <strong>{lot.occupancy_pct}%</strong>
                  <span>{he.spots.pct}</span>
                </div>
              </div>
              <p className="muted small">
                {he.spots.updated(lot.age_s ?? 0)} · {he.spots.estimate}
              </p>
              {lot.status === "stale" && (
                <p className="error" role="alert">
                  {he.spots.staleWarning}
                </p>
              )}
            </>
          )}
          <LotVideo lotKey={lot.key} />
          <p className="muted small">{he.spots.legend}</p>
          {lot.occupied !== null && <Sparkline points={lot.history} max={lot.total} />}
        </section>
      )}
    </div>
  );
}
