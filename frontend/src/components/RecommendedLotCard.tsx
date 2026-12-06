import { useState } from "react";
import { he } from "../i18n/he";
import { navigateUrl } from "../lib/places";
import type { RecommendedLot } from "../api/services";
import { statusLabel } from "./LotCard";

function formatMinutes(seconds: number | null): string {
  if (seconds === null) return he.lot.routeUnavailable;
  return he.lot.minutes(Math.round(seconds / 60));
}

function formatTime(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Intl.DateTimeFormat("he-IL", {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "Asia/Jerusalem",
    }).format(new Date(iso));
  } catch {
    return "—";
  }
}

function formatPrice(total_agorot: number | null, status: string): string {
  if (status !== "exact" || total_agorot === null) return he.lot.unknownCost;
  if (total_agorot === 0) return he.lot.freeCost;
  return `${he.common.shekel}${(total_agorot / 100).toFixed(2)}`;
}

interface Props {
  lot: RecommendedLot;
  rank?: number;
  selected?: boolean;
  onSelect?: () => void;
  comparing?: boolean;
  onToggleCompare?: () => void;
  compareDisabled?: boolean;
}

export function RecommendedLotCard({ lot, rank, selected, onSelect, comparing, onToggleCompare, compareDisabled }: Props) {
  const [showTariffs, setShowTariffs] = useState(false);

  return (
    <article
      className={`card lot recommended-lot ${selected ? "selected" : ""}`}
      data-testid="recommended-lot-card"
      onClick={onSelect}
      style={{ cursor: onSelect ? "pointer" : undefined }}
    >
      <header className="card-head">
        {rank !== undefined && <span className="rank-badge">{rank}</span>}
        <h3>{lot.name}</h3>
        <span className={`badge status-${lot.availability.tier}`}>
          {statusLabel(lot.availability.tier)}
        </span>
      </header>

      {lot.availability.is_stale && (
        <p className="warning" role="alert">
          <strong>&#x26A0; {he.lot.stale}</strong>{" "}
          {he.lot.staleDetail(lot.availability.freshness_minutes)}
        </p>
      )}
      {lot.availability.source === "forecast" && (
        <p className="note">
          <strong>{he.lot.forecast}</strong>: {he.lot.forecastDetail}
        </p>
      )}
      {lot.availability.source === "sample" && (
        <p className="note">
          <span className="badge sample">{he.lot.sample}</span> {he.lot.sampleDetail}
        </p>
      )}
      {lot.availability.source === "none" && <p className="note">{he.lot.unknownSource}</p>}
      {!lot.availability.is_stale &&
        lot.availability.source === "live" &&
        lot.availability.freshness_minutes !== null && (
          <p className="muted small">
            {he.lot.live} &middot; {he.lot.freshness(lot.availability.freshness_minutes)}
          </p>
        )}

      <dl className="facts">
        {lot.arrival_prediction && (
          <>
            <dt>{he.lot.futureAvailability}</dt>
            <dd>
              {lot.arrival_prediction.prediction_status === "synthetic_demo"
                ? `${he.lot.syntheticPrediction}: ${lot.arrival_prediction.probability_available === null ? "—" : `${Math.round(lot.arrival_prediction.probability_available * 100)}%`}`
                : lot.arrival_prediction.validated_for_production && lot.arrival_prediction.probability_available !== null
                  ? `${Math.round(lot.arrival_prediction.probability_available * 100)}%`
                  : he.lot.predictionUnavailable}
            </dd>
          </>
        )}
        {lot.address && (
          <>
            <dt>{he.lot.address}</dt>
            <dd>{lot.address}</dd>
          </>
        )}
        <dt>{he.lot.drivingDuration}</dt>
        <dd>{lot.driving.status === "exact" ? formatMinutes(lot.driving.duration_seconds) : he.lot.routeUnavailable}</dd>
        {lot.driving.provider === "mock" && (
          <>
            <dt>{he.lot.syntheticRoute}</dt>
            <dd>{he.lot.syntheticRouteDetail}</dd>
          </>
        )}
        <dt>{he.lot.walkingDuration}</dt>
        <dd>{lot.walking.status === "exact" ? formatMinutes(lot.walking.duration_seconds) : he.lot.routeUnavailable}</dd>
        <dt>{he.lot.parkingArrival}</dt>
        <dd dir="ltr">{formatTime(lot.parking_arrival_at)}</dd>
        <dt>{he.lot.destArrival}</dt>
        <dd dir="ltr">{formatTime(lot.destination_arrival_at)}</dd>
        <dt>{he.lot.totalCost}</dt>
        <dd className="price">{formatPrice(lot.price.total_agorot, lot.price.status)}</dd>
        <dt>{he.lot.distance}</dt>
        <dd dir="ltr">{Math.round(lot.distance_m)} {he.common.meters}</dd>
      </dl>

      {lot.ranking.reasons.length > 0 && (
        <ul className="reasons small muted">
          {lot.ranking.reasons.map((r, i) => (
            <li key={i}>{r}</li>
          ))}
        </ul>
      )}

      {lot.ranking.limitations.length > 0 && (
        <ul className="limitations small warning-text">
          {lot.ranking.limitations.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      )}

      <div className="booking-actions">
        {onToggleCompare && (
          <button
            type="button"
            className={comparing ? "secondary" : "link"}
            disabled={!comparing && compareDisabled}
            onClick={(e) => { e.stopPropagation(); onToggleCompare(); }}
          >
            {comparing ? he.lot.removeFromCompare : he.lot.addToCompare}
          </button>
        )}
        <button
          type="button"
          className="secondary"
          onClick={(e) => { e.stopPropagation(); setShowTariffs((v) => !v); }}
        >
          {he.lot.showTariffs}
        </button>
        <a
          className="btn secondary"
          href={navigateUrl(lot.lat, lot.lon)}
          target="_blank"
          rel="noreferrer"
          onClick={(e) => e.stopPropagation()}
        >
          {he.lot.navigateLot}
        </a>
      </div>

      {showTariffs && (
        <p className="note muted small" role="note">
          {he.lot.noTariff}
        </p>
      )}
    </article>
  );
}
