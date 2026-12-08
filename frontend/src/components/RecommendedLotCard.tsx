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
  return status === "estimated" ? `${he.lot.estimatedCost}: ${amount}` : amount;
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
  const prediction = lot.arrival_prediction;
  const probability = prediction?.availability_probability;
  const showProbability = probability !== null && probability !== undefined && (
    prediction?.validated_for_production || prediction?.serving_mode === "synthetic"
  );
  const forecastLabel = showProbability
    ? probability === 0
      ? he.lot.predictedFull
      : probability === 1
        ? he.lot.predictedAvailable
        : he.lot.availabilityChance
    : he.lot.predictionUnavailable;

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
        <span className={`badge status-${lot.current_occupancy?.tier ?? lot.availability.tier}`}>
          {statusLabel(lot.current_occupancy?.tier ?? lot.availability.tier)}
        </span>
      </header>

      <section className="forecast-primary" aria-label={he.lot.futureAvailability}>
        <div className="forecast-primary-head">
          <strong>{he.lot.futureAvailability}</strong>
          <span className="forecast-value">
            {showProbability ? `${forecastLabel} · ${Math.round((probability ?? 0) * 100)}%` : forecastLabel}
          </span>
        </div>
        <div
          className={`forecast-scale ${showProbability ? "has-probability" : "is-unavailable"}`}
          role="img"
          aria-label={showProbability ? `${forecastLabel}: ${Math.round((probability ?? 0) * 100)}%` : forecastLabel}
          data-testid="forecast-availability-scale"
        >
          <span className="forecast-gradient" />
          {showProbability && (
            <span className="forecast-marker" style={{ left: `${(probability ?? 0) * 100}%` }} />
          )}
        </div>
        <div className="forecast-scale-labels" aria-hidden="true">
          <span>0%</span><span>50%</span><span>100%</span>
        </div>
        {prediction?.serving_mode === "synthetic" && (
          <p className="note small">{he.lot.syntheticPrediction}</p>
        )}
        {prediction?.predicted_status !== undefined && prediction.predicted_status !== "UNKNOWN" && (
          <p className="muted small">
            {he.lot.predictedStatus}: {statusLabel(prediction.predicted_status)}
          </p>
        )}
        {prediction && (
          <p className="muted small">
            {he.lot.forecastReliability}: {he.lot.reliability[prediction.reliability]}
          </p>
        )}
        {prediction?.confidence !== null && prediction?.confidence !== undefined && (
          <p className="muted small">
            {he.lot.predictionConfidence}: {Math.round(prediction.confidence * 100)}%
          </p>
        )}
        {prediction?.model_version && (
          <p className="muted small">{he.lot.modelVersion}: {prediction.model_version}</p>
        )}
        {prediction?.unavailable_reason && (
          <p className="muted small">{he.lot.predictionReason}: {prediction.unavailable_reason}</p>
        )}
        {prediction && prediction.limitations.length > 0 && (
          <div className="warning-text small">
            <strong>{he.lot.predictionLimitations}</strong>
            <ul>{prediction.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul>
          </div>
        )}
      </section>

      <p className="muted small current-occupancy">
        {he.lot.currentOccupancy}: {statusLabel(lot.current_occupancy?.tier ?? lot.availability.tier)}
        {lot.current_occupancy?.is_stale && ` · ${he.lot.stale}`}
      </p>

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
        {lot.address && (
          <>
            <dt>{he.lot.address}</dt>
            <dd>{lot.address}</dd>
          </>
        )}
        <dt>{he.lot.parkingArrival}</dt>
        <dd dir="ltr">{formatTime(lot.parking_arrival_at)}</dd>
        <dt>{he.lot.totalCost}</dt>
        <dd className="price">{formatPrice(lot)}</dd>
        <dt>{he.lot.tariffConfidenceLabel}</dt>
        <dd>{he.lot.tariffConfidence[lot.price.tariff_confidence]}</dd>
        <dt>{he.lot.walkingDuration}</dt>
        <dd>{lot.walking.status === "exact" ? formatMinutes(lot.walking.duration_seconds) : he.lot.routeUnavailable}</dd>
        <dt>{he.lot.distance}</dt>
        <dd dir="ltr">{Math.round(lot.distance_m)} {he.common.meters}</dd>
        <dt>{he.lot.drivingDuration}</dt>
        <dd>{lot.driving.status === "exact" ? formatMinutes(lot.driving.duration_seconds) : he.lot.routeUnavailable}</dd>
        <dt>{he.lot.destArrival}</dt>
        <dd dir="ltr">{formatTime(lot.destination_arrival_at)}</dd>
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
          {lot.price.unavailable_reason && <span>{lot.price.unavailable_reason}</span>}
        </div>
      )}
    </article>
  );
}
