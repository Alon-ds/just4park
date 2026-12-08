import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { statusLabel } from "./LotCard";
import { navigateUrl } from "../lib/places";

function formatMinutes(seconds: number | null): string {
  if (seconds === null) return he.lot.routeUnavailable;
  return he.lot.minutes(Math.round(seconds / 60));
}

function formatPrice(total_agorot: number | null, status: string): string {
  if (status !== "exact" || total_agorot === null) return he.lot.unknownCost;
  if (total_agorot === 0) return he.lot.freeCost;
  return `${he.common.shekel}${(total_agorot / 100).toFixed(2)}`;
}

function formatTariffSource(lot: RecommendedLot): string {
  if (!lot.price.tariff_source) return he.lot.noTariff;
  if (!lot.price.tariff_verified_at) return lot.price.tariff_source;
  const verifiedAt = new Intl.DateTimeFormat("he-IL", {
    dateStyle: "medium",
    timeZone: "Asia/Jerusalem",
  }).format(new Date(lot.price.tariff_verified_at));
  return `${lot.price.tariff_source} · ${he.lot.tariffVerifiedAt} ${verifiedAt}`;
}

interface Props {
  lots: RecommendedLot[];
  onClose: () => void;
}

const ROWS: { label: string; get: (lot: RecommendedLot) => string }[] = [
  {
    label: he.lot.futureAvailability,
    get: (lot) => {
      const prediction = lot.arrival_prediction;
      if (!prediction || prediction.availability_probability === null) return he.lot.predictionUnavailable;
      const value = `${Math.round(prediction.availability_probability * 100)}%`;
      return prediction.validated_for_production ? value : `${he.lot.syntheticPrediction}: ${value}`;
    },
  },
  {
    label: he.lot.predictedStatus,
    get: (lot) => statusLabel(lot.arrival_prediction?.predicted_status ?? "UNKNOWN"),
  },
  {
    label: he.lot.forecastReliability,
    get: (lot) => {
      const prediction = lot.arrival_prediction;
      if (!prediction) return he.lot.reliability.insufficient_data;
      const reliability = he.lot.reliability[prediction.reliability];
      return prediction.confidence === null
        ? reliability
        : `${reliability} · ${he.lot.predictionConfidence} ${Math.round(prediction.confidence * 100)}%`;
    },
  },
  {
    label: he.lot.modelVersion,
    get: (lot) => lot.arrival_prediction?.model_version ?? he.lot.predictionUnavailable,
  },
  {
    label: he.lot.parkingArrival,
    get: (lot) => lot.parking_arrival_at ? new Intl.DateTimeFormat("he-IL", {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "Asia/Jerusalem",
    }).format(new Date(lot.parking_arrival_at)) : "—",
  },
  {
    label: he.lot.currentOccupancy,
    get: (lot) => statusLabel(lot.current_occupancy?.tier ?? lot.availability.tier),
  },
  { label: he.lot.drivingDuration, get: (l) => l.driving.status === "exact" ? formatMinutes(l.driving.duration_seconds) : he.lot.routeUnavailable },
  { label: he.lot.walkingDuration, get: (l) => l.walking.status === "exact" ? formatMinutes(l.walking.duration_seconds) : he.lot.routeUnavailable },
  { label: he.lot.totalCost, get: (l) => formatPrice(l.price.total_agorot, l.price.status) },
  {
    label: he.lot.tariffSource,
    get: formatTariffSource,
  },
  { label: he.lot.distance, get: (l) => `${Math.round(l.distance_m)} ${he.common.meters}` },
];

export function LotComparePanel({ lots, onClose }: Props) {
  if (lots.length < 2) return null;

  return (
    <section className="card compare-panel" aria-label={he.lot.compareSelected}>
      <div className="card-head" style={{ justifyContent: "space-between" }}>
        <h3>{he.lot.compareSelected}</h3>
        <button type="button" className="link" onClick={onClose}>{he.lot.clearCompare}</button>
      </div>
      <div className="compare-table-wrapper">
        <table className="compare-table">
          <thead>
            <tr>
              <th></th>
              {lots.map((l) => (
                <th key={l.lot_id}>
                  {l.name}
                  <br />
                  <span className={`badge status-${l.availability.tier}`}>
                    {statusLabel(l.availability.tier)}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <tr key={row.label}>
                <td className="compare-label">{row.label}</td>
                {lots.map((l) => (
                  <td key={l.lot_id}>{row.get(l)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="booking-actions">
        {lots.map((l) => (
          <a
            key={l.lot_id}
            className="btn secondary"
            href={navigateUrl(l.lat, l.lon)}
            target="_blank"
            rel="noreferrer"
          >
            {he.lot.navigateLot} — {l.name}
          </a>
        ))}
      </div>
    </section>
  );
}
