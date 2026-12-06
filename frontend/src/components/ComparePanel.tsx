import { he } from "../i18n/he";
import { statusLabel } from "./LotCard";
import type { EnrichedLot } from "../types";

function formatDuration(seconds: number): string {
  const mins = Math.round(seconds / 60);
  if (mins < 60) return `${mins} ${he.enriched.minutes}`;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return m > 0 ? `${h} ${he.enriched.hours} ${m} ${he.enriched.minutes}` : `${h} ${he.enriched.hours}`;
}

function formatPrice(agorot: number): string {
  return `${he.common.shekel}${(agorot / 100).toFixed(2)}`;
}

export function ComparePanel({
  items,
  onRemove,
  onClear,
}: {
  items: EnrichedLot[];
  onRemove: (lotId: string) => void;
  onClear: () => void;
}) {
  if (items.length === 0) return null;

  return (
    <section className="compare-panel card" data-testid="compare-panel">
      <header className="compare-header">
        <h2>{he.enriched.compareTitle}</h2>
        <button type="button" className="btn secondary small" onClick={onClear}>
          {he.enriched.clearCompare}
        </button>
      </header>
      <div className="compare-table" role="table">
        <div className="compare-row compare-row-header" role="row">
          <div className="compare-cell" role="columnheader" />
          {items.map((item) => (
            <div className="compare-cell" role="columnheader" key={item.lot.id}>
              <strong>{item.lot.name}</strong>
              <button
                type="button"
                className="btn-icon"
                onClick={() => onRemove(item.lot.id)}
                aria-label={he.enriched.removeFromCompare}
              >
                ×
              </button>
            </div>
          ))}
        </div>
        <div className="compare-row" role="row">
          <div className="compare-cell label" role="rowheader">{he.enriched.status}</div>
          {items.map((item) => (
            <div className="compare-cell" role="cell" key={item.lot.id}>
              <span className={`badge status-${item.lot.status}`}>{statusLabel(item.lot.status)}</span>
            </div>
          ))}
        </div>
        <div className="compare-row" role="row">
          <div className="compare-cell label" role="rowheader">{he.enriched.distance}</div>
          {items.map((item) => (
            <div className="compare-cell" role="cell" key={item.lot.id}>
              {item.lot.distance_m != null ? `${Math.round(item.lot.distance_m)} ${he.common.meters}` : he.enriched.na}
            </div>
          ))}
        </div>
        <div className="compare-row" role="row">
          <div className="compare-cell label" role="rowheader">{he.enriched.walking}</div>
          {items.map((item) => (
            <div className="compare-cell" role="cell" key={item.lot.id}>
              {item.walking ? formatDuration(item.walking.duration_seconds) : he.enriched.na}
            </div>
          ))}
        </div>
        <div className="compare-row" role="row">
          <div className="compare-cell label" role="rowheader">{he.enriched.price}</div>
          {items.map((item) => (
            <div className="compare-cell" role="cell" key={item.lot.id}>
              {item.price?.status === "exact" && item.price.total_agorot != null
                ? formatPrice(item.price.total_agorot)
                : he.enriched.priceUnavailable}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
