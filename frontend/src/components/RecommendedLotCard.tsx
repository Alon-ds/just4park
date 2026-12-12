import { useState } from "react";
import { he } from "../i18n/he";
import { navigateUrl } from "../lib/places";
import type { RecommendedLot } from "../api/services";
import { forecastLabel as availabilityLabel } from "../lib/forecastLabel";
import { currentOccupancyLabel, formatObservationTime } from "../lib/currentOccupancy";
import { compactMinutes, formatParkingPrice } from "../lib/parkingPresentation";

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

function formatVerifiedAt(iso: string | null): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (!Number.isFinite(date.getTime())) return null;
  return new Intl.DateTimeFormat("he-IL", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Jerusalem",
  }).format(date);
}

interface Props {
  lot: RecommendedLot;
  durationMinutes?: number;
  fixedExitAt?: string | null;
  rank?: number;
  selected?: boolean;
  onSelect?: () => void;
  comparing?: boolean;
  onToggleCompare?: () => void;
  compareDisabled?: boolean;
  walkingDestination?: { lat: number; lon: number } | null;
  onShowWalkingRoute?: () => void;
  favorite?: boolean;
  favoriteBusy?: boolean;
  favoriteDisabled?: boolean;
  onToggleFavorite?: () => void;
}

function formatDuration(minutes: number | null): string | null {
  if (minutes === null || minutes <= 0) return null;
  return he.lot.minutes(minutes);
}

export function RecommendedLotCard({ lot, durationMinutes, fixedExitAt, rank, selected, onSelect, comparing, onToggleCompare, compareDisabled, walkingDestination, onShowWalkingRoute, favorite, favoriteBusy, favoriteDisabled, onToggleFavorite }: Props) {
  const [showTariffs, setShowTariffs] = useState(false);
  const prediction = lot.arrival_prediction;
  const probability = prediction?.availability_probability;
  const isExperimentalPreview = prediction?.serving_mode === "experimental"
    && prediction.validated_for_production !== true;
  const showProbability = prediction?.validated_for_production === true && probability !== null && probability !== undefined;
  const fallbackLabels: Record<string, string> = { AVAILABLE: "פנוי", LIMITED: "פנוי מעט", FULL: "מלא", CLOSED: "סגור", UNKNOWN: he.lot.predictionUnavailable };
  const forecastStatus = showProbability ? availabilityLabel(probability)
    : prediction?.estimate_source && prediction.estimate_source !== "no_evidence" ? fallbackLabels[prediction.predicted_status] : he.lot.predictionUnavailable;
  const fallbackNote = prediction?.estimate_source === "current_persistence" ? "הערכה לפי מצב נוכחי"
    : prediction?.estimate_source && prediction.estimate_source !== "no_evidence" && prediction.estimate_source !== "model" ? "הערכה לפי נתוני עבר" : null;
  const currentOccupancy = lot.current_occupancy ?? lot.availability;
  const currentStatus = currentOccupancyLabel(
    currentOccupancy.tier,
    currentOccupancy.source,
    currentOccupancy.is_stale,
  );
  const observedAt = currentOccupancy.source === "live"
    ? formatObservationTime(currentOccupancy.observed_at)
    : null;
  const arrivalMs = lot.parking_arrival_at ? Date.parse(lot.parking_arrival_at) : NaN;
  const requestedExitMs = fixedExitAt ? Date.parse(fixedExitAt) : NaN;
  const candidateExitAt = fixedExitAt && Number.isFinite(requestedExitMs)
    ? fixedExitAt
    : !fixedExitAt && Number.isFinite(arrivalMs) && durationMinutes
      ? new Date(arrivalMs + durationMinutes * 60_000).toISOString()
      : null;
  const actualDurationMinutes = fixedExitAt
    ? Number.isFinite(arrivalMs) && Number.isFinite(requestedExitMs)
      ? Math.floor((requestedExitMs - arrivalMs) / 60_000)
      : null
    : durationMinutes ?? null;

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
      </header>

      <section className="forecast-primary" aria-label={he.lot.futureAvailability}>
        <div className="forecast-primary-head">
          <strong>{he.lot.futureAvailability}</strong>
          <span dir="ltr">{formatTime(prediction?.target_arrival_at ?? lot.parking_arrival_at)}</span>
          <span className="forecast-value">{forecastStatus}</span>
        </div>
        {fallbackNote && <p className="muted small">{fallbackNote}</p>}
        {isExperimentalPreview && <p className="muted small">אין תחזית מאומתת לשעה זו</p>}
      </section>

      <dl className="facts">
        <dt>{he.lot.totalCost}</dt>
        <dd className="price">{formatParkingPrice(lot)}</dd>
        <dt>{he.lot.drivingDuration}</dt>
        <dd>{lot.driving.status === "exact" ? compactMinutes(lot.driving.duration_seconds) : he.lot.routeUnavailable}</dd>
        <dt>{he.lot.walkingDuration}</dt>
        <dd>{lot.walking.status === "exact" ? compactMinutes(lot.walking.duration_seconds) : he.lot.routeUnavailable}</dd>
      </dl>

      <details className="parking-details">
        <summary>פרטי חניה</summary>
        <div className="details-grid">
          {lot.address && <><span>{he.lot.address}</span><strong>{lot.address}</strong></>}
          <span>{he.lot.walkingDistance}</span><strong>{lot.walking.distance_meters == null ? he.lot.walkingDistanceUnavailable : `${Math.round(lot.walking.distance_meters)} ${he.common.meters}`}</strong>
          <span>{he.lot.parkingArrival}</span><strong dir="ltr">{formatTime(lot.parking_arrival_at)}</strong>
          {formatDuration(actualDurationMinutes) && <><span>{he.lot.parkingDuration}</span><strong>{formatDuration(actualDurationMinutes)}</strong></>}
          {candidateExitAt && <><span>{he.lot.parkingExit}</span><strong dir="ltr">{formatTime(candidateExitAt)}</strong></>}
          <span>{he.lot.tariffSource}</span><strong>{lot.price.tariff_source ?? he.lot.noTariff}</strong>
        </div>
      </details>

      <section className="current-occupancy" data-testid="current-occupancy" aria-label={he.lot.currentOccupancy}>
        <strong>{he.lot.currentOccupancy}: {currentStatus}</strong>
        <p className="muted small">
          {he.lot.lastObservedAt}: {observedAt ?? he.lot.observationUnavailable}
        </p>
        {currentOccupancy.source === "live" && currentOccupancy.is_stale && (
          <p className="warning" role="alert">
            <strong>&#x26A0; {he.lot.stale}</strong>{" "}
            {he.lot.staleDetail(currentOccupancy.freshness_minutes)}
          </p>
        )}
        {currentOccupancy.source !== "live" && <p className="note">{currentStatus}</p>}
      </section>

      <div className="booking-actions">
        {lot.walking.status === "exact" && lot.walking.geometry && lot.walking.geometry.length > 1 && onShowWalkingRoute && (
          <button type="button" className="btn secondary" onClick={(e) => { e.stopPropagation(); onShowWalkingRoute(); }}>
            {he.lot.walkingRoute}
          </button>
        )}
        {walkingDestination && lot.walking.status === "exact" && (!lot.walking.geometry || lot.walking.geometry.length < 2) && (
          <a className="btn secondary" href={`https://www.google.com/maps/dir/?api=1&origin=${lot.lat},${lot.lon}&destination=${walkingDestination.lat},${walkingDestination.lon}&travelmode=walking`} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>
            {he.lot.walkingRoute}
          </a>
        )}
        {onSelect && (
          <button
            type="button"
            className="secondary"
            onClick={(e) => { e.stopPropagation(); onSelect(); }}
          >
            {he.lot.showOnMap}
          </button>
        )}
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
        {onToggleFavorite && (
          <button
            type="button"
            className="secondary"
            disabled={favoriteBusy || favoriteDisabled}
            aria-pressed={favorite === true}
            onClick={(e) => { e.stopPropagation(); onToggleFavorite(); }}
          >
            {favoriteBusy ? he.common.loading : favorite ? he.lot.removeFavorite : he.lot.saveFavorite}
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
        <div className="note muted small" role="note">
          {lot.price.tariff_source ? (
            <>
              <strong>{he.lot.tariffSource}: </strong>
              {lot.price.tariff_source_url ? (
                <a href={lot.price.tariff_source_url} target="_blank" rel="noreferrer">
                  {lot.price.tariff_source}
                </a>
              ) : lot.price.tariff_source}
              {formatVerifiedAt(lot.price.tariff_verified_at) && (
                <span> · {he.lot.tariffVerifiedAt} {formatVerifiedAt(lot.price.tariff_verified_at)}</span>
              )}
              {formatVerifiedAt(lot.price.tariff_observed_at) && (
                <span> · {he.lot.tariffObservedAt} {formatVerifiedAt(lot.price.tariff_observed_at)}</span>
              )}
            </>
          ) : (
            he.lot.noTariff
          )}
          {lot.price.applied_tariff_rules.length > 0 && (
            <>
              <strong> · {he.lot.appliedTariffRules}</strong>
              <ul>{lot.price.applied_tariff_rules.map((rule) => <li key={rule}>{rule}</li>)}</ul>
            </>
          )}
          {lot.price.limitations.length > 0 && (
            <>
              <strong>{he.lot.priceLimitations}</strong>
              <ul>{lot.price.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul>
            </>
          )}
          {lot.price.status === "estimated" && (
            <p>{he.lot.estimateDisclaimer}</p>
          )}
          {lot.price.unavailable_reason && (
            <span>{lot.price.unavailable_reason === "tariff provenance is not verified"
              ? "אין תעריף מאומת"
              : lot.price.unavailable_reason}</span>
          )}
        </div>
      )}
    </article>
  );
}
