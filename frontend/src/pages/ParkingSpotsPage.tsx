import { useCallback, useEffect, useRef, useState } from "react";
import { errorMessage } from "../api/client";
import { spotsApi } from "../api/services";
import { useAuth } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import type { SpotLot } from "../types";

const POLL_MS = 2000;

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

export function ParkingSpotsPage() {
  const { hasRole } = useAuth();
  const [lots, setLots] = useState<SpotLot[] | null>(null);
  const [key, setKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [frame, setFrame] = useState<Blob | null>(null);
  const timer = useRef<number | null>(null);
  const frameUrl = useObjectUrl(frame);
  const isHost = hasRole("host");

  const poll = useCallback(async () => {
    try {
      const all = await spotsApi.listLots();
      setLots(all);
      setError(null);
      const current = key || all[0]?.key || "";
      if (current !== key) setKey(current);
      const lot = all.find((l) => l.key === current);
      if (lot && lot.occupied !== null) setFrame(await spotsApi.frame(current));
    } catch (e) {
      setError(errorMessage(e));
    }
  }, [key]);

  useEffect(() => {
    if (!isHost) return;
    void poll();
    timer.current = window.setInterval(() => void poll(), POLL_MS);
    return () => {
      if (timer.current !== null) window.clearInterval(timer.current);
    };
  }, [poll, isHost]);

  if (!isHost) {
    return (
      <section className="card narrow">
        <p>{he.host.needHost}</p>
      </section>
    );
  }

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
            <select value={key} onChange={(e) => { setFrame(null); setKey(e.target.value); }}>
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
              <Sparkline points={lot.history} max={lot.total} />
            </>
          )}
          {frameUrl && (
            <div className="gate-frame spots-frame">
              <img src={frameUrl} alt={he.spots.frameAlt} />
            </div>
          )}
          <p className="muted small">{he.spots.legend}</p>
        </section>
      )}
    </div>
  );
}
