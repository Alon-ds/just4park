import { useState } from "react";
import { he } from "../i18n/he";
import { navigateUrl } from "../lib/places";
import type { RecommendedLot } from "../api/services";
import { currentOccupancyLabel } from "../lib/currentOccupancy";
import { compactMinutes, formatParkingPrice, formatParkingPriceShort } from "../lib/parkingPresentation";
import { forecastStatusLabel } from "../lib/forecastStatus";

/** Hour and minute in Israel time, or a dash when the time is missing or invalid. */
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

/** Date and time a tariff was verified, in Israel time; null when missing or invalid. */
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

/** Props of the recommended-lot card. */
interface Props {
  /** The recommended lot to show. */
  lot: RecommendedLot;
  /** Parking duration used for the price, in minutes. */
  durationMinutes?: number;
  /** Called when the user changes the duration. */
  onDurationChange?: (minutes: number) => void;
  /** Fixed exit time, when the user chose an exit time instead of a duration. */
  fixedExitAt?: string | null;
  /** Position in the ranked list (1 is best). */
  rank?: number;
  /** True when this card is selected on the map. */
  selected?: boolean;
  /** Called when the card is clicked. */
  onSelect?: () => void;
  /** True when the lot is part of the comparison. */
  comparing?: boolean;
  /** Adds or removes the lot from the comparison. */
  onToggleCompare?: () => void;
  /** True when the comparison is full and this lot cannot be added. */
  compareDisabled?: boolean;
  /** The destination, used to draw the walking route from the lot. */
  walkingDestination?: { lat: number; lon: number } | null;
  /** Shows the walking route on the map. */
  onShowWalkingRoute?: () => void;
  /** True when the lot is in the user's favourites. */
  favorite?: boolean;
  /** True while the favourite change is being saved. */
  favoriteBusy?: boolean;
  /** True when favourites cannot be changed (for example while signed out). */
  favoriteDisabled?: boolean;
  /** Adds or removes the lot from the favourites. */
  onToggleFavorite?: () => void;
}

/** Shape as well as colour tells the states apart. */
function StatusIcon({ tier }: { tier: string }) {
  const mark =
    tier === "AVAILABLE" ? "m7.5 12.4 3 3 6-6.6"
    : tier === "LIMITED" ? "M12 7v6M12 16.6v.1"
    : tier === "FULL" || tier === "CLOSED" ? "M8 12h8"
    : "M9.6 9.4a2.5 2.5 0 1 1 3.4 2.3c-.7.3-1 .8-1 1.6M12 16.7v.1";
  return (
    <svg className="lot-status-icon" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="10.5" />
      <path d={mark} />
    </svg>
  );
}

/** Hebrew text for a duration in minutes, or null when it is missing or not positive. */
function formatDuration(minutes: number | null): string | null {
  if (minutes === null || minutes <= 0) return null;
  return he.lot.minutes(minutes);
}

/**
 * Card for one ranked parking lot: availability now and at arrival, price, driving and walking
 * time, tariff details, and actions to select, compare, favourite, navigate and show the walk.
 */
export function RecommendedLotCard({ lot, durationMinutes, onDurationChange, fixedExitAt, rank, selected, onSelect, comparing, onToggleCompare, compareDisabled, walkingDestination, onShowWalkingRoute, favorite, favoriteBusy, favoriteDisabled, onToggleFavorite }: Props) {
  const [showTariffs, setShowTariffs] = useState(false);
  const forecastStatus = forecastStatusLabel(lot);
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

  const forecastTime = formatTime(lot.arrival_prediction?.target_arrival_at ?? lot.parking_arrival_at);
  const forecastKnown = forecastStatus !== he.lot.predictionUnavailable;
  const currentKnown = currentStatus !== he.lot.currentStatusUnknown;
  const isStale = currentOccupancy.source === "live" && currentOccupancy.is_stale;
  // Nothing is known about availability: one quiet line instead of several "unknown" chips.
  const availabilityMissing = !currentKnown && !forecastKnown && !isStale;
  // Current status unknown but a forecast exists: show only the forecast, so the card does not
  // say "unknown" and "expected available" side by side.
  const forecastOnly = !currentKnown && forecastKnown && !isStale;

  const fullPrice = formatParkingPrice(lot);
  const [shortPrice, provider] = formatParkingPriceShort(lot).split(" · ");
  const priceKnown = shortPrice !== he.lot.unknownCost;
  // An estimate is always labelled next to the number itself, never only inside the details.
  const priceNote = !priceKnown
    ? null
    : lot.price.status === "estimated"
      ? [fullPrice.split(":")[0], provider].filter(Boolean).join(" · ")
      : actualDurationMinutes && actualDurationMinutes > 0 ? he.lot.priceForStay(actualDurationMinutes) : null;

  const { capacity, free_spots: freeSpots } = lot;
  const spotCounts = currentKnown && capacity && freeSpots != null ? he.lot.spotCounts(freeSpots, capacity) : null;

  const walkKnown = lot.walking.status === "exact" && lot.walking.duration_seconds !== null;
  const straightLineMeters = Number.isFinite(lot.distance_m) ? Math.round(lot.distance_m / 10) * 10 : null;

  return (
    <article
      className={`card lot recommended-lot ${selected ? "selected" : ""}`}
      data-testid="recommended-lot-card"
      onClick={onSelect}
      style={{ cursor: onSelect ? "pointer" : undefined }}
    >
      <header className="lot-title">
        {rank !== undefined && <span className="lot-rank">{rank}</span>}
        <h3>{lot.name}</h3>
        {lot.is_demo && <span className="lot-demo-tag" data-testid="demo-tag">{he.lot.demoTag}</span>}
      </header>

      <div className="lot-key-facts">
        <div className={`lot-fact${priceKnown ? "" : " is-unknown"}`}>
          {shortPrice === fullPrice ? (
            <strong>{fullPrice}</strong>
          ) : (
            <>
              <strong aria-hidden="true">{shortPrice}</strong>
              <span className="sr-only">{fullPrice}</span>
            </>
          )}
          {priceNote && <small aria-hidden={lot.price.status === "estimated" || undefined}>{priceNote}</small>}
        </div>
        <div className={`lot-fact${walkKnown ? "" : " is-unknown"}`}>
          {walkKnown ? (
            <>
              <strong>{compactMinutes(lot.walking.duration_seconds)}</strong>
              <small>{he.lot.walk}</small>
            </>
          ) : (
            <>
              <strong>{he.lot.walkUnknown}</strong>
              {straightLineMeters !== null && <small>{he.lot.straightLine(straightLineMeters)}</small>}
            </>
          )}
        </div>
      </div>

      <div className="lot-status">
        <section
          className={availabilityMissing ? "lot-availability is-missing" : "lot-availability"}
          data-testid="current-occupancy"
          data-tier={currentKnown ? currentOccupancy.tier : "UNKNOWN"}
          aria-label={he.lot.currentOccupancy}
        >
          <span className={forecastOnly ? "lot-pill sr-only" : "lot-pill"}>
            <StatusIcon tier={currentKnown ? currentOccupancy.tier : "UNKNOWN"} />
            <span className={availabilityMissing ? "sr-only" : undefined}>
              <span className="sr-only">{he.lot.currentOccupancy}: </span>{currentStatus}
            </span>
            {availabilityMissing && <span>{he.lot.availabilityMissing}</span>}
          </span>
          {spotCounts && <p className="lot-counts">{spotCounts}</p>}
          {isStale && (
            <p className="lot-stale" role="alert">
              <strong>{he.lot.stale}.</strong>{" "}
              {he.lot.staleDetail(currentOccupancy.freshness_minutes)}
            </p>
          )}
        </section>
        {forecastKnown && (
          <p className="lot-forecast" data-testid="arrival-forecast">
            {he.lot.expectedAtArrival}{forecastTime !== "—" && <> (<span dir="ltr">{forecastTime}</span>)</>}:{" "}
            <strong>{forecastStatus}</strong>
          </p>
        )}
      </div>

      <a
        className="btn lot-navigate"
        href={navigateUrl(lot.lat, lot.lon)}
        target="_blank"
        rel="noreferrer"
        aria-label={he.lot.navigateLot}
        onClick={(e) => e.stopPropagation()}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 3 3 10.5l7.5 3L13.5 21z" /></svg>
        {he.lot.navigateShort}
      </a>

      <details className="lot-more" onClick={(e) => e.stopPropagation()}>
        <summary>{he.lot.moreDetails}</summary>
        <div className="lot-more-actions">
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
              className="secondary"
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
            className="secondary lot-tariffs-toggle"
            aria-expanded={showTariffs}
            onClick={(e) => { e.stopPropagation(); setShowTariffs((v) => !v); }}
          >
            {he.lot.showTariffs}
          </button>
        </div>
        <div className="details-grid">
          {lot.address && <><span>{he.lot.address}</span><strong>{lot.address}</strong></>}
          <span>{he.lot.drivingDuration}</span><strong>{lot.driving.status === "exact" ? compactMinutes(lot.driving.duration_seconds) : he.lot.routeUnavailable}</strong>
          <span>{he.lot.walkingDistance}</span><strong>{lot.walking.distance_meters == null ? he.lot.walkingDistanceUnavailable : `${Math.round(lot.walking.distance_meters)} ${he.common.meters}`}</strong>
          {!forecastKnown && <><span>{he.lot.futureAvailability}</span><strong>{forecastStatus}</strong></>}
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
          <span>{he.lot.tariffSource}</span><strong>{lot.is_demo ? he.lot.demoTariff : lot.price.tariff_source?.includes("פנגו") ? "פנגו" : lot.price.tariff_source ? "תעריף מאומת" : he.lot.noTariff}</strong>
        </div>
        {showTariffs && (
          <div className="note muted small" role="note">
            {lot.price.tariff_source ? (
              <>
                <strong>{he.lot.tariffSource}: </strong>
                {lot.price.tariff_source_url && !lot.is_demo ? (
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
              <p>{lot.is_demo ? he.lot.demoDisclaimer : he.lot.estimateDisclaimer}</p>
            )}
            {lot.price.unavailable_reason && (
              <span>{lot.price.unavailable_reason === "tariff provenance is not verified"
                ? "אין תעריף מאומת"
                : lot.price.unavailable_reason}</span>
            )}
          </div>
        )}
      </details>
    </article>
  );
}
