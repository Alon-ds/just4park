import { useCallback, useEffect, useState } from "react";
import { API, errorMessage } from "../api/client";
import { spotsApi } from "../api/services";
import { he } from "../i18n/he";
import type { SpotLot } from "../types";

const POLL_MS = 2000;
const TOKEN_REFRESH_MS = 8 * 60 * 1000; // stream tokens live 10 minutes

/** Occupied-spots history as a tiny inline sparkline. */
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
        const { token } = await spotsApi.streamToken(lotKey);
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

export function ParkingSpotsPage() {
  const [lots, setLots] = useState<SpotLot[] | null>(null);
  const [key, setKey] = useState("");
  const [error, setError] = useState<string | null>(null);

  const poll = useCallback(async () => {
    try {
      const all = await spotsApi.listLots();
      setLots(all);
      setError(null);
      if (!key && all[0]) setKey(all[0].key);
    } catch (e) {
      setError(errorMessage(e));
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

      {error && (
        <p className="error" role="alert">
          {he.spots.failed} {error}
        </p>
      )}
      {lots !== null && lots.length === 0 && (
        <section className="card">
          <p className="muted">{he.spots.noLots}</p>
        </section>
      )}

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
