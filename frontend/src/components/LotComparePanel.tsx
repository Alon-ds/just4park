import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { statusLabel } from "./LotCard";
import { navigateUrl } from "../lib/places";
import { forecastLabel } from "../lib/forecastLabel";
import { currentOccupancyLabel, formatObservationTime } from "../lib/currentOccupancy";

function formatMinutes(seconds: number | null): string {
  if (seconds === null) return he.lot.routeUnavailable;
  return he.lot.minutes(Math.round(seconds / 60));
}

function formatPrice(lot: RecommendedLot): string {
  const { total_agorot, status, tariff_confidence } = lot.price;
  if ((status !== "exact" && status !== "estimated") || total_agorot === null) {
    return he.lot.unknownCost;
  }
  const amount = total_agorot === 0
    ? he.lot.freeCost
    : `${he.common.shekel}${(total_agorot / 100).toFixed(2)}`;
  return status === "estimated" && tariff_confidence === "published_estimate"
    ? `${he.lot.estimatedCost}: ${total_agorot === 0 ? he.lot.freeCost : `כ־${(total_agorot / 100).toFixed(2)} ${he.common.shekel}`}`
    : status === "exact" && tariff_confidence === "verified"
      ? amount
      : he.lot.unknownCost;
}

function formatTariffSource(lot: RecommendedLot): string {
  if (!lot.price.tariff_source) return he.lot.noTariff;
  const formatDate = (value: string | null) => value ? new Intl.DateTimeFormat("he-IL", {
    dateStyle: "medium",
    timeZone: "Asia/Jerusalem",
  }).format(new Date(value)) : null;
  const verifiedAt = formatDate(lot.price.tariff_verified_at);
  const observedAt = formatDate(lot.price.tariff_observed_at);
  return [
    lot.price.tariff_source,
    verifiedAt && `${he.lot.tariffVerifiedAt} ${verifiedAt}`,
    observedAt && `${he.lot.tariffObservedAt} ${observedAt}`,
  ].filter(Boolean).join(" · ");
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
      if (!prediction?.validated_for_production) {
        return he.lot.predictionUnavailable;
      }
      return forecastLabel(prediction.availability_probability);
    },
  },
  {
    label: he.lot.predictedStatus,
    get: (lot) => lot.arrival_prediction?.validated_for_production
      ? statusLabel(lot.arrival_prediction.predicted_status)
      : he.lot.predictionUnavailable,
  },
  {
    label: he.lot.forecastReliability,
    get: (lot) => {
      const prediction = lot.arrival_prediction;
      if (!prediction) return he.lot.reliability.insufficient_data;
      const reliability = he.lot.reliability[prediction.reliability];
      return reliability;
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
    get: (lot) => {
      const current = lot.current_occupancy ?? lot.availability;
      return currentOccupancyLabel(current.tier, current.source);
    },
  },
  {
    label: he.lot.currentOccupancyFreshness,
    get: (lot) => {
      const current = lot.current_occupancy ?? lot.availability;
      const observed = current.source === "live"
        ? formatObservationTime(current.observed_at) ?? he.lot.observationUnavailable
        : he.lot.observationUnavailable;
      return current.source === "live" && current.is_stale ? `${observed} · ${he.lot.stale}` : observed;
    },
  },
  { label: he.lot.drivingDuration, get: (l) => l.driving.status === "exact" ? formatMinutes(l.driving.duration_seconds) : he.lot.routeUnavailable },
  { label: he.lot.walkingDuration, get: (l) => l.walking.status === "exact" ? formatMinutes(l.walking.duration_seconds) : he.lot.routeUnavailable },
  { label: he.lot.walkingDistance, get: (l) => l.walking.distance_meters == null ? he.lot.walkingDistanceUnavailable : `${Math.round(l.walking.distance_meters)} ${he.common.meters}` },
  { label: he.lot.totalCost, get: formatPrice },
  {
    label: he.lot.tariffConfidenceLabel,
    get: (lot) => he.lot.tariffConfidence[lot.price.tariff_confidence],
  },
  {
    label: he.lot.tariffSource,
    get: formatTariffSource,
  },
  { label: he.lot.straightLineDistance, get: (l) => `${Math.round(l.distance_m)} ${he.common.meters}` },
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
