import { he } from "../i18n/he";
import { navigateUrl } from "../lib/places";
import type { Lot, LotStatus, PriceEstimate, WalkingEstimate } from "../types";

export function statusLabel(status: LotStatus): string {
  return he.status[status] ?? he.status.UNKNOWN;
}

function tariff(text: string | null | undefined, value: number | null | undefined, unit = "") {
  if (text?.trim()) return text;
  if (value == null) return null;
  const price = `${he.common.shekel}${value}`;
  return unit ? `${price} ${unit}` : price;
}

function LotFact({ label, value }: { label: string; value?: string | number | null }) {
  if (value == null || (typeof value === "string" && !value.trim())) return null;
  return (
    <>
      <dt>{label}</dt>
      <dd style={{ whiteSpace: "pre-wrap" }}>{value}</dd>
    </>
  );
}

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

export function LotCard({
  lot,
  selected,
  walking,
  price,
  onCompare,
  isCompared,
}: {
  lot: Lot;
  selected?: boolean;
  walking?: WalkingEstimate | null;
  price?: PriceEstimate | null;
  onCompare?: () => void;
  isCompared?: boolean;
}) {
  const forecast = lot.source === "forecast";
  const noData = lot.source === "none";
  const sample = lot.source === "sample";
  return (
    <article className={`card lot ${selected ? "selected" : ""}`} data-testid="lot-card">
      <header className="card-head">
        <h3>{lot.name}</h3>
        <span className={`badge status-${lot.status}`}>{statusLabel(lot.status)}</span>
      </header>

      {lot.is_stale && (
        <p className="warning" role="alert">
          <strong>⚠ {he.lot.stale}</strong> {he.lot.staleDetail(lot.freshness_minutes)}
        </p>
      )}
      {forecast && (
        <p className="note">
          <strong>{he.lot.forecast}</strong>: {he.lot.forecastDetail}
        </p>
      )}
      {sample && (
        <p className="note">
          <span className="badge sample">{he.lot.sample}</span> {he.lot.sampleDetail}
        </p>
      )}
      {noData && <p className="note">{he.lot.unknownSource}</p>}
      {!lot.is_stale && !forecast && !noData && !sample && lot.freshness_minutes !== null && (
        <p className="muted small">
          {he.lot.live} · {he.lot.freshness(lot.freshness_minutes)}
        </p>
      )}

      <dl className="facts">
        <LotFact label={he.lot.address} value={lot.address} />
        <LotFact label={he.lot.openingHours} value={lot.opening_hours} />
        <LotFact label={he.lot.capacity} value={lot.capacity} />
        {lot.free_spots != null && lot.capacity != null && !forecast && !noData && (
          <>
            <dt>{he.lot.freeSpots}</dt>
            <dd data-testid="free-spots">{he.lot.freeSpotsValue(lot.free_spots, lot.capacity)}</dd>
          </>
        )}
        <LotFact
          label={he.lot.tariffDay}
          value={tariff(lot.tariff_day_text, lot.tariff_day, he.lot.perHour) ?? he.lot.noTariff}
        />
        <LotFact
          label={he.lot.tariffNight}
          value={tariff(lot.tariff_night_text, lot.tariff_night, he.lot.perHour) ?? he.lot.noTariff}
        />
        <LotFact label={he.lot.tariffDaily} value={tariff(lot.tariff_daily_text, lot.tariff_daily)} />
        <LotFact label={he.lot.tariffNotes} value={lot.tariff_notes} />
        {lot.distance_m !== null && (
          <>
            <dt>{he.lot.distance}</dt>
            <dd>
              {Math.round(lot.distance_m)} {he.common.meters}
            </dd>
          </>
        )}
      </dl>

      {walking && (
        <p className="enriched-row" data-testid="walking-eta">
          <strong>{he.enriched.walkingEta}:</strong> {formatDuration(walking.duration_seconds)}
        </p>
      )}
      {price && price.status === "exact" && price.total_agorot != null && (
        <p className="enriched-row" data-testid="price-estimate">
          <strong>{he.enriched.priceEstimate}:</strong> {formatPrice(price.total_agorot)}
        </p>
      )}
      {price && price.status !== "exact" && (
        <p className="enriched-row muted" data-testid="price-unavailable">
          {he.enriched.priceUnavailable}
        </p>
      )}

      <div className="card-actions">
        <a className="btn secondary" href={navigateUrl(lot.lat, lot.lon)} target="_blank" rel="noreferrer">
          {he.common.navigate}
        </a>
        {onCompare && (
          <button type="button" className={`btn ${isCompared ? "primary" : "secondary"}`} onClick={onCompare}>
            {isCompared ? he.enriched.removeFromCompare : he.enriched.addToCompare}
          </button>
        )}
      </div>
    </article>
  );
}
