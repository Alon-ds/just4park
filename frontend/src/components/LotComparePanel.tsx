import { he } from "../i18n/he";
import type { RecommendedLot } from "../api/services";
import { navigateUrl } from "../lib/places";
import { forecastLabel } from "../lib/forecastLabel";
import { currentOccupancyLabel } from "../lib/currentOccupancy";
import { compactMinutes, formatParkingPrice } from "../lib/parkingPresentation";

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
    label: he.lot.currentOccupancy,
    get: (lot) => {
      const current = lot.current_occupancy ?? lot.availability;
      return currentOccupancyLabel(current.tier, current.source, current.is_stale);
    },
  },
  { label: he.lot.totalCost, get: formatParkingPrice },
  { label: he.lot.walkingDuration, get: (l) => l.walking.status === "exact" ? compactMinutes(l.walking.duration_seconds) : he.lot.routeUnavailable },
  { label: he.lot.drivingDuration, get: (l) => l.driving.status === "exact" ? compactMinutes(l.driving.duration_seconds) : he.lot.routeUnavailable },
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
