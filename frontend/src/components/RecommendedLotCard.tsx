import { useState } from "react";
import { he } from "../i18n/he";
import { navigateUrl } from "../lib/places";
import type { RecommendedLot } from "../api/services";
import { currentOccupancyLabel } from "../lib/currentOccupancy";
import { compactMinutes, formatParkingPrice, formatParkingPriceShort } from "../lib/parkingPresentation";
import { forecastStatusLabel } from "../lib/forecastStatus";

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
  onDurationChange?: (minutes: number) => void;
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

export function RecommendedLotCard({ lot, durationMinutes, onDurationChange, fixedExitAt, rank, selected, onSelect, comparing, onToggleCompare, compareDisabled, walkingDestination, onShowWalkingRoute, favorite, favoriteBusy, favoriteDisabled, onToggleFavorite }: Props) {
  const [showTariffs, setShowTariffs] = useState(false);
  const prediction = lot.arrival_prediction;
  const forecastStatus = forecastStatusLabel(lot);
  const arrivalTier = forecastStatus !== he.lot.predictionUnavailable
    ? prediction?.predicted_status ?? "UNKNOWN"
    : "UNKNOWN";
  const currentOccupancy = lot.current_occupancy ?? lot.availability;
  const currentStatus = currentOccupancyLabel(
    currentOccupancy.tier,
    currentOccupancy.source,
    currentOccupancy.is_stale,
  );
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
      <header className="card-head lot-head">
        {rank !== undefined && <span className="rank-badge">{rank}</span>}
        <h3>{lot.name}</h3>
        <span className="lot-price" aria-hidden="true" data-label={formatParkingPriceShort(lot)} />
      </header>

      <div className="avail-rail">
        <section className="current-occupancy avail-pill" data-testid="current-occupancy" data-tier={currentOccupancy.tier} aria-label={he.lot.currentOccupancy}>
          <span className="avail-dot" aria-hidden="true" />
          <strong>{he.lot.currentOccupancy}: {currentStatus}</strong>
          {currentOccupancy.source === "live" && currentOccupancy.is_stale && (
            <p className="warning small" role="alert">
              <strong>&#x26A0; {he.lot.stale}</strong>{" "}
              {he.lot.staleDetail(currentOccupancy.freshness_minutes)}
            </p>
          )}
        </section>
        <span className="avail-arrow" aria-hidden="true">&#x2190;</span>
        <section className="forecast-primary avail-pill is-arrival" data-tier={arrivalTier} aria-label={he.lot.futureAvailability}>
          <span className="avail-dot" aria-hidden="true" />
          <div className="forecast-primary-head">
            <strong>{he.lot.futureAvailability}</strong>
            <span dir="ltr">{formatTime(prediction?.target_arrival_at ?? lot.parking_arrival_at)}</span>
            <span className="forecast-value">{forecastStatus}</span>
          </div>
        </section>
      </div>
      {currentOccupancy.source !== "live" && <p className="sr-only">{currentStatus}</p>}

      <dl className="facts lot-facts">
        <dt className="sr-only">{he.lot.totalCost}</dt>
        <dd className="price sr-only">{formatParkingPrice(lot)}</dd>
        <dt><svg className="fact-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 17h14v-5l-2-5H7l-2 5z"/><circle cx="8" cy="17" r="1.5"/><circle cx="16" cy="17" r="1.5"/></svg><span className="sr-only">{he.lot.drivingDuration}</span></dt>
        <dd>{lot.driving.status === "exact" ? compactMinutes(lot.driving.duration_seconds) : he.lot.routeUnavailable}</dd>
        <dt><svg className="fact-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="13" cy="4" r="2"/><path d="m10 21 2-7 3 3v5M8 12l3-4 3 2 3 1"/></svg><span className="sr-only">{he.lot.walkingDuration}</span></dt>
        <dd>{lot.walking.status === "exact" ? compactMinutes(lot.walking.duration_seconds) : he.lot.routeUnavailable}</dd>
      </dl>

      <div className="booking-actions lot-actions">
        <a
          className="btn lot-navigate"
          href={navigateUrl(lot.lat, lot.lon)}
          target="_blank"
          rel="noreferrer"
          onClick={(e) => e.stopPropagation()}
        >
          {he.lot.navigateLot}
        </a>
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
          className="link lot-tariffs-toggle"
          aria-expanded={showTariffs}
          onClick={(e) => { e.stopPropagation(); setShowTariffs((v) => !v); }}
        >
          {he.lot.showTariffs}
        </button>
      </div>


      <details className="parking-details">
        <summary>פרטי חניה</summary>
        <div className="details-grid">
          {lot.address && <><span>{he.lot.address}</span><strong>{lot.address}</strong></>}
          <span>{he.lot.walkingDistance}</span><strong>{lot.walking.distance_meters == null ? he.lot.walkingDistanceUnavailable : `${Math.round(lot.walking.distance_meters)} ${he.common.meters}`}</strong>
          <span>{he.lot.parkingArrival}</span><strong dir="ltr">{formatTime(lot.parking_arrival_at)}</strong>
          {formatDuration(actualDurationMinutes) && <><span>{he.lot.parkingDuration}</span><strong>{formatDuration(actualDurationMinutes)}</strong></>}
          {!fixedExitAt && durationMinutes !== undefined && (
            <label className="pricing-duration-control" onClick={(event) => event.stopPropagation()}>
              <span>{he.lot.parkingDuration} לתמחור</span>
              <input
                type="number"
                min="15"
                max="1440"
                step="15"
                value={durationMinutes}
                aria-label={`${he.lot.parkingDuration} לתמחור`}
                onChange={(event) => onDurationChange?.(Number(event.target.value))}
              />
            </label>
          )}
          {candidateExitAt && <><span>{he.lot.parkingExit}</span><strong dir="ltr">{formatTime(candidateExitAt)}</strong></>}
          <span>{he.lot.tariffSource}</span><strong>{lot.price.tariff_source?.includes("פנגו") ? "פנגו" : lot.price.tariff_source ? "תעריף מאומת" : he.lot.noTariff}</strong>
        </div>
      </details>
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
