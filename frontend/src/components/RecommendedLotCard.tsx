import { useState } from "react";
import { he } from "../i18n/he";
import { navigateUrl } from "../lib/places";
import type { RecommendedLot } from "../api/services";
import { statusLabel } from "./LotCard";
import { forecastLabel as availabilityLabel } from "../lib/forecastLabel";
import { currentOccupancyLabel, formatObservationTime } from "../lib/currentOccupancy";
import { walkingDistanceCategory } from "../lib/walkingDistance";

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

function formatPrice(lot: RecommendedLot): string {
  const { total_agorot, status, tariff_confidence } = lot.price;
  if (
    total_agorot === null
    || (status === "exact" && tariff_confidence !== "verified")
    || (status === "estimated" && tariff_confidence !== "published_estimate")
    || (status !== "exact" && status !== "estimated")
  ) {
    return he.lot.unknownCost;
  }
  const amount = total_agorot === 0
    ? he.lot.freeCost
    : `${he.common.shekel}${(total_agorot / 100).toFixed(2)}`;
  if (status === "estimated") {
    const approximate = total_agorot === 0
      ? `כ־0 ${he.common.shekel}`
      : `כ־${(total_agorot / 100).toFixed(2)} ${he.common.shekel}`;
    const label = lot.price.tariff_source?.includes("פנגו") ? "פנגו · " : "";
    return `${label}${he.lot.estimatedCost}: ${approximate}`;
  }
  return amount;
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
  const [showForecastFactors, setShowForecastFactors] = useState(false);
  const prediction = lot.arrival_prediction;
  const probability = prediction?.availability_probability;
  const isExperimentalPreview = prediction?.serving_mode === "experimental"
    && prediction.validated_for_production !== true;
  const showProbability = (prediction?.validated_for_production === true || isExperimentalPreview)
    && probability !== null && probability !== undefined;
  const forecastStatus = showProbability ? availabilityLabel(probability) : he.lot.predictionUnavailable;
  const currentOccupancy = lot.current_occupancy ?? lot.availability;
  const currentStatus = currentOccupancyLabel(
    currentOccupancy.tier,
    currentOccupancy.source,
    currentOccupancy.is_stale,
  );
  const observedAt = currentOccupancy.source === "live"
    ? formatObservationTime(currentOccupancy.observed_at)
    : null;
  const hasVerifiedForecastFactors = prediction?.validated_for_production
    && prediction.contributing_factors.length > 0;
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
        {isExperimentalPreview && (
          <p className="warning-text small">{he.lot.experimentalPreview}</p>
        )}
        {prediction?.validated_for_production && prediction.predicted_status !== "UNKNOWN" && (
          <p className="muted small">
            {he.lot.predictedStatus}: {statusLabel(prediction.predicted_status)}
          </p>
        )}
        {prediction && (
          <details className="prediction-diagnostics">
            <summary>{he.lot.researchDiagnostics}</summary>
            <div className="muted small">
              <p>{he.lot.forecastReliability}: {he.lot.reliability[prediction.reliability]}</p>
              {prediction.model_version && <p>{he.lot.modelVersion}: {prediction.model_version}</p>}
              {prediction.unavailable_reason && <p>{he.lot.predictionReason}: {prediction.unavailable_reason}</p>}
              {prediction.limitations.length > 0 && <><strong>{he.lot.predictionLimitations}</strong><ul>{prediction.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul></>}
            </div>
          </details>
        )}
        {hasVerifiedForecastFactors && (
          <>
            <button
              type="button"
              className="link small"
              aria-expanded={showForecastFactors}
              onClick={() => setShowForecastFactors((value) => !value)}
            >
              {he.lot.whyForecast}
            </button>
            {showForecastFactors && (
              <div className="muted small" role="note">
                <strong>{he.lot.forecastFactors}</strong>
                <ul>{prediction.contributing_factors.map((factor) => <li key={factor}>{factor}</li>)}</ul>
              </div>
            )}
          </>
        )}
      </section>

      <dl className="facts">
        <dt>{he.lot.totalCost}</dt>
        <dd className="price">{formatPrice(lot)}</dd>
        <dt>{he.lot.drivingDuration}</dt>
        <dd>{lot.driving.status === "exact" ? formatMinutes(lot.driving.duration_seconds) : he.lot.routeUnavailable}</dd>
        <dt>{he.lot.walkingDuration}</dt>
        <dd>{lot.walking.status === "exact" ? formatMinutes(lot.walking.duration_seconds) : he.lot.routeUnavailable}</dd>
        <dt>{he.lot.walkingDistance}</dt>
        <dd>{lot.walking.distance_meters == null ? he.lot.walkingDistanceUnavailable : `${Math.round(lot.walking.distance_meters)} ${he.common.meters} · ${he.lot.walkingDistanceCategories[walkingDistanceCategory(lot.walking.distance_meters)]}`}</dd>
        <dt>{he.lot.straightLineDistance}</dt>
        <dd dir="ltr">{Math.round(lot.distance_m)} {he.common.meters}</dd>
        {lot.address && (
          <>
            <dt>{he.lot.address}</dt>
            <dd>{lot.address}</dd>
          </>
        )}
        <dt>{he.lot.parkingArrival}</dt>
        <dd dir="ltr">{formatTime(lot.parking_arrival_at)}</dd>
        {formatDuration(actualDurationMinutes) && (
          <>
            <dt>{he.lot.parkingDuration}</dt>
            <dd>{formatDuration(actualDurationMinutes)}</dd>
          </>
        )}
        {candidateExitAt && (
          <>
            <dt>{he.lot.parkingExit}</dt>
            <dd dir="ltr">{formatTime(candidateExitAt)}</dd>
          </>
        )}
        <dt>{he.lot.tariffConfidenceLabel}</dt>
        <dd>{he.lot.tariffConfidence[lot.price.tariff_confidence]}</dd>
        <dt>{he.lot.destArrival}</dt>
        <dd dir="ltr">{formatTime(lot.destination_arrival_at)}</dd>
      </dl>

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
        {currentOccupancy.source === "forecast" && (
          <p className="note"><strong>{he.lot.forecast}</strong>: {he.lot.forecastDetail}</p>
        )}
        {currentOccupancy.source === "sample" && (
          <p className="note"><span className="badge sample">{he.lot.sample}</span> {he.lot.sampleDetail}</p>
        )}
        {currentOccupancy.source === "none" && <p className="note">{he.lot.unknownSource}</p>}
      </section>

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
