import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { savedLotsApi } from "../api/services";
import { he } from "../i18n/he";
import { navigateUrl } from "../lib/places";
import type { SavedLotOut } from "../types";

export function SavedLotsPage() {
  const [lots, setLots] = useState<SavedLotOut[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(() => {
    let cancelled = false;
    setLoadFailed(false);
    savedLotsApi
      .list()
      .then((list) => { if (!cancelled) setLots(list); })
      .catch(() => { if (!cancelled) setLoadFailed(true); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => load(), [load]);

  async function remove(lotId: string) {
    setBusyId(lotId);
    setProblem(null);
    try {
      await savedLotsApi.remove(lotId);
      setLots((list) => (list ?? []).filter((lot) => lot.lot_id !== lotId));
    } catch {
      setProblem(he.favorites.removeFailed);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="stack">
      <h1>{he.favorites.title}</h1>
      {loadFailed && lots === null && (
        <div className="stack">
          <p className="error" role="alert">{he.favorites.loadFailed}</p>
          <button type="button" className="secondary" onClick={() => void load()}>{he.common.retry}</button>
        </div>
      )}
      {problem && <p className="error" role="alert">{problem}</p>}
      {lots === null && !loadFailed && <p className="muted">{he.common.loading}</p>}
      {lots !== null && lots.length === 0 && (
        <div className="stack">
          <p>{he.favorites.empty}</p>
          <p className="muted">{he.favorites.emptyHint}</p>
          <Link to="/">{he.favorites.searchAgain}</Link>
        </div>
      )}
      <div className="cards">
        {(lots ?? []).map((lot) => (
          <article key={lot.lot_id} className="card stack" data-testid="saved-lot">
            <h2>{lot.name}</h2>
            {lot.address && <p className="muted">{lot.address}</p>}
            <div className="row">
              <a className="btn" href={navigateUrl(lot.lat, lot.lon)} target="_blank" rel="noreferrer">
                {he.lot.navigateLot}
              </a>
              <button
                type="button"
                className="secondary"
                disabled={busyId === lot.lot_id}
                onClick={() => void remove(lot.lot_id)}
              >
                {busyId === lot.lot_id ? he.common.loading : he.lot.removeFavorite}
              </button>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
