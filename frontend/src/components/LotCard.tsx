import { he } from "../i18n/he";
import { navigateUrl } from "../lib/places";
import type { Lot, LotStatus } from "../types";

/** Hebrew label for a lot status; unknown values fall back to "unknown". */
export function statusLabel(status: LotStatus): string {
  return he.status[status] ?? he.status.UNKNOWN;
}

/** Tariff text for display: the published text if there is one, else the price with its unit, else null. */
function tariff(text: string | null | undefined, value: number | null | undefined, unit = "") {
  if (text?.trim()) return text;
  if (value == null) return null;
  const price = `${he.common.shekel}${value}`;
  return unit ? `${price} ${unit}` : price;
}

/** One label and value row in the lot facts list; renders nothing when the value is empty. */
function LotFact({ label, value }: { label: string; value?: string | number | null }) {
  if (value == null || (typeof value === "string" && !value.trim())) return null;
  return (
    <>
      <dt>{label}</dt>
      <dd style={{ whiteSpace: "pre-wrap" }}>{value}</dd>
    </>
  );
}

/** Card for a public lot: status and data freshness, address, hours, capacity, tariffs, distance, and a navigate link. */
export function LotCard({ lot, selected }: { lot: Lot; selected?: boolean }) {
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

      <a className="btn secondary" href={navigateUrl(lot.lat, lot.lon)} target="_blank" rel="noreferrer">
        {he.common.navigate}
      </a>
    </article>
  );
}
