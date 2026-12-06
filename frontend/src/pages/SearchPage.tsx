import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { errorMessage } from "../api/client";
import { lotsApi, marketplaceApi, routinesApi } from "../api/services";
import { AddressInput } from "../components/AddressInput";
import { ArrivalTimeField } from "../components/ArrivalTimeField";
import { ListingCard } from "../components/ListingCard";
import { LotCard } from "../components/LotCard";
import { RoutinesPanel } from "../components/RoutinesPanel";
import { Map, MARKER_COLORS } from "../components/Map";
import type { MapMarker } from "../components/Map";
import { he } from "../i18n/he";
import { PLACES, TEL_AVIV_CENTER } from "../lib/places";
import { todaySuggestion } from "../lib/suggestion";
import { localInputToUtcIso, toLocalInput } from "../lib/time";
import type { ListingSearchItem, Lot, ParkingKind, Routine, SearchFormState } from "../types";

interface Results {
  lots: Lot[] | null; // null = that request failed
  listings: ListingSearchItem[] | null;
  startAt: string;
  endAt: string;
  parkingKind: ParkingKind;
  lotsFailed: boolean;
  listingsFailed: boolean;
  serial: number;
}

interface QuoteState {
  lotId: string;
  totalAgorot: number | null;
  status: string;
  arrivalAt: string;
  exitAt: string;
  searchSerial: number;
}

function initialFormState(): SearchFormState {
  const departureAt = toLocalInput(new Date(Date.now() + 30 * 60_000));
  const exitAt = toLocalInput(new Date(Date.now() + 30 * 60_000 + 2 * 3600_000));
  return {
    destinationLabel: "",
    destinationLat: null,
    destinationLon: null,
    departureAt,
    arrivalAt: departureAt,
    arrivalIsManual: false,
    exitAt,
    radiusM: 800,
    maxPrice: "",
    parkingKind: "both",
  };
}

export function SearchPage() {
  const [form, setForm] = useState<SearchFormState>(initialFormState);
  const [picked, setPicked] = useState<{ lat: number; lon: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [results, setResults] = useState<Results | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [routinesError, setRoutinesError] = useState<string | null>(null);
  const [routeBusy, setRouteBusy] = useState(false);
  const [routeError, setRouteError] = useState<string | null>(null);
  const [quote, setQuote] = useState<QuoteState | null>(null);
  const [quoteBusy, setQuoteBusy] = useState<string | null>(null);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  const searchSerial = useRef(0);
  const routeSerial = useRef(0);
  const quoteSerial = useRef(0);
  const unmounted = useRef(false);

  useEffect(() => {
    unmounted.current = false;
    return () => {
      unmounted.current = true;
    };
  }, []);

  // Proactive suggestion: needs the saved routines as soon as the page opens.
  useEffect(() => {
    let cancelled = false;
    routinesApi
      .list()
      .then((r) => !cancelled && setRoutines(r))
      .catch(() => !cancelled && setRoutinesError(he.routines.loadFailed));
    return () => {
      cancelled = true;
    };
  }, []);
  const suggestion = useMemo(() => todaySuggestion(routines), [routines]);

  const dest = useMemo(() => {
    if (form.destinationLat !== null && form.destinationLon !== null) {
      return { lat: form.destinationLat, lon: form.destinationLon };
    }
    if (picked) return picked;
    return { lat: PLACES[0].lat, lon: PLACES[0].lon };
  }, [form.destinationLat, form.destinationLon, picked]);

  function invalidateSearch() {
    searchSerial.current += 1;
    setBusy(false);
    setError(null);
    setResults(null);
    setSelected(null);
    invalidateQuote();
  }

  function invalidateRoute() {
    routeSerial.current += 1;
    setRouteBusy(false);
    setRouteError(null);
  }

  function invalidateQuote() {
    quoteSerial.current += 1;
    setQuote(null);
    setQuoteBusy(null);
    setQuoteError(null);
  }

  function invalidateAutoEta() {
    setForm((f) =>
      f.arrivalIsManual ? f : { ...f, arrivalAt: f.departureAt },
    );
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (form.destinationLabel.trim() && (form.destinationLat === null || form.destinationLon === null)) {
      setError(he.search.chooseSuggestedDestination);
      return;
    }
    void runSearch(dest, form.arrivalAt, form.exitAt, form.parkingKind);
  }

  async function calculateArrival() {
    if (routeBusy) return;
    if (form.destinationLabel.trim() && form.destinationLat === null) {
      setRouteError(he.search.chooseSuggestedDestination);
      return;
    }
    if (!navigator.geolocation) {
      setRouteError(he.search.locationUnavailable);
      return;
    }
    const myRouteId = ++routeSerial.current;
    setRouteBusy(true);
    setRouteError(null);
    const snapshotDest = { ...dest };
    const snapshotDeparture = form.departureAt;
    let locationResolved = false;
    try {
      const position = await new Promise<GeolocationPosition>((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(resolve, reject, { timeout: 10000, maximumAge: 0 }),
      );
      locationResolved = true;
      if (myRouteId !== routeSerial.current) return;
      const origin = { lat: position.coords.latitude, lon: position.coords.longitude };
      const route = await lotsApi.drivingEta(origin, snapshotDest, localInputToUtcIso(snapshotDeparture));
      if (unmounted.current) return;
      if (myRouteId !== routeSerial.current) return;
      setForm((current) => current.arrivalIsManual ? current : {
        ...current,
        arrivalAt: toLocalInput(new Date(route.arrival_at)),
      });
    } catch {
      if (myRouteId !== routeSerial.current) return;
      setRouteError(locationResolved ? he.search.routeUnavailable : he.search.locationUnavailable);
    } finally {
      if (myRouteId === routeSerial.current) {
        setRouteBusy(false);
      }
    }
  }

  function applySuggestion() {
    if (!suggestion || busy) return;
    const target = { lat: suggestion.routine.destination_lat, lon: suggestion.routine.destination_lon };
    setPicked(target);
    invalidateRoute();
    invalidateAutoEta();
    const oldDurationMs = Math.max(
      new Date(localInputToUtcIso(form.exitAt)).getTime() -
        new Date(localInputToUtcIso(form.departureAt)).getTime(),
      2 * 3600_000,
    );
    const newExitAt = toLocalInput(
      new Date(new Date(localInputToUtcIso(suggestion.when)).getTime() + oldDurationMs),
    );
    setForm((f) => ({
      ...f,
      destinationLabel: suggestion.destinationName,
      destinationLat: target.lat,
      destinationLon: target.lon,
      departureAt: suggestion.when,
      arrivalAt: suggestion.when,
      arrivalIsManual: false,
      exitAt: newExitAt,
    }));
    void runSearch(target, suggestion.when, newExitAt, form.parkingKind);
  }

  async function runSearch(
    target: { lat: number; lon: number },
    arrivalLocal: string,
    exitLocal: string,
    parkingKind: ParkingKind,
  ) {
    if (!arrivalLocal || !exitLocal) {
      setError(he.search.invalidRange);
      return;
    }
    const arrivalMs = new Date(localInputToUtcIso(arrivalLocal)).getTime();
    const exitMs = new Date(localInputToUtcIso(exitLocal)).getTime();
    if (exitMs <= arrivalMs) {
      setError(he.search.exitTimeBeforeArrival);
      return;
    }

    const serial = ++searchSerial.current;
    invalidateQuote();
    setBusy(true);
    setError(null);
    setSelected(null);
    const startAt = localInputToUtcIso(arrivalLocal);
    const endAt = localInputToUtcIso(exitLocal);
    const base = {
      lat: target.lat,
      lon: target.lon,
      radius_m: form.radiusM,
      vehicle_type: "car" as const,
    };

    const shouldSearchLots = parkingKind === "public" || parkingKind === "both";
    const shouldSearchListings = parkingKind === "private" || parkingKind === "both";

    const [lotsRes, listingsRes] = await Promise.allSettled([
      shouldSearchLots
        ? lotsApi.search({ ...base, at: startAt })
        : Promise.resolve({ lots: [], partial_error: null }),
      shouldSearchListings
        ? marketplaceApi.searchListings({
            ...base,
            start_at: startAt,
            end_at: endAt,
            ...(form.maxPrice !== "" ? { max_price: Number(form.maxPrice) } : {}),
          })
        : Promise.resolve(null as ListingSearchItem[] | null),
    ]);
    if (serial !== searchSerial.current) return;
    if (unmounted.current) return;
    setBusy(false);
    const lotsFailed = shouldSearchLots && lotsRes.status === "rejected";
    const listingsFailed = shouldSearchListings && listingsRes.status === "rejected";
    if ((!shouldSearchLots || lotsFailed) && (!shouldSearchListings || listingsFailed)) {
      const reason = lotsRes.status === "rejected" ? lotsRes.reason : listingsRes.status === "rejected" ? listingsRes.reason : undefined;
      setError(`${he.search.bothFailed} ${errorMessage(reason)}`);
      setResults(null);
      return;
    }
    const lots = lotsRes.status === "fulfilled" ? lotsRes.value.lots : null;
    setResults({
      lots,
      listings: listingsRes.status === "fulfilled" ? listingsRes.value : null,
      startAt,
      endAt,
      parkingKind,
      lotsFailed,
      listingsFailed,
      serial,
    });
  }

  const topLots = useMemo(() => results?.lots?.slice(0, 3) ?? null, [results?.lots]);

  async function calculatePrice(lotId: string) {
    if (!results || quoteBusy) return;
    const myQuoteId = ++quoteSerial.current;
    const boundArrival = results.startAt;
    const boundExit = results.endAt;
    const boundSearchSerial = results.serial;
    setQuoteBusy(lotId);
    setQuoteError(null);
    setQuote(null);
    try {
      const result = await lotsApi.quote({
        lotOrListingId: lotId,
        arrivalAt: boundArrival,
        exitAt: boundExit,
      });
      if (unmounted.current) return;
      if (myQuoteId !== quoteSerial.current) return;
      setQuote({
        lotId,
        totalAgorot: result.totalAgorot,
        status: result.calculationStatus,
        arrivalAt: boundArrival,
        exitAt: boundExit,
        searchSerial: boundSearchSerial,
      });
    } catch (reason) {
      if (myQuoteId !== quoteSerial.current) return;
      setQuoteError(errorMessage(reason));
    } finally {
      if (myQuoteId === quoteSerial.current) {
        setQuoteBusy(null);
      }
    }
  }

  const visibleQuote = useMemo(() => {
    if (!quote || !results) return null;
    if (quote.searchSerial !== results.serial) return null;
    if (quote.arrivalAt !== results.startAt || quote.exitAt !== results.endAt) return null;
    return quote;
  }, [quote, results]);

  const markers: MapMarker[] = [
    ...(topLots ?? []).map((l) => ({
      id: `lot:${l.id}`,
      lat: l.lat,
      lon: l.lon,
      kind: l.status,
      label: l.name,
    })),
    ...(results?.listings ?? []).map((l) => ({
      id: `listing:${l.id}`,
      lat: l.lat,
      lon: l.lon,
      kind: "PRIVATE" as const,
      label: he.listing.title,
    })),
  ];

  function handleDestinationChange(label: string, coords: { lat: number; lon: number } | null) {
    invalidateSearch();
    invalidateRoute();
    invalidateAutoEta();
    setForm((f) => ({
      ...f,
      destinationLabel: label,
      destinationLat: coords?.lat ?? null,
      destinationLon: coords?.lon ?? null,
    }));
    setPicked(coords);
  }

  function handleDepartureChange(v: string) {
    invalidateSearch();
    invalidateRoute();
    invalidateAutoEta();
    setForm((f) => ({
      ...f,
      departureAt: v,
      arrivalAt: f.arrivalIsManual ? f.arrivalAt : v,
    }));
  }

  function handleArrivalChange(v: string, isManual: boolean) {
    invalidateSearch();
    setForm((f) => ({
      ...f,
      arrivalAt: isManual ? v : f.departureAt,
      arrivalIsManual: isManual,
    }));
  }

  function handleExitChange(v: string) {
    invalidateSearch();
    setForm((f) => ({ ...f, exitAt: v }));
  }

  function handleMapClick(lat: number, lon: number) {
    invalidateSearch();
    invalidateRoute();
    invalidateAutoEta();
    setPicked({ lat, lon });
    setForm((f) => ({ ...f, destinationLabel: "", destinationLat: lat, destinationLon: lon }));
  }

  return (
    <div className="search-layout">
      <div className="stack">
      {suggestion && (
        <div className="card suggestion" data-testid="suggestion">
          <p>{he.search.suggestion.leavingToday(suggestion.time, suggestion.destinationName)}</p>
          <button type="button" onClick={applySuggestion} disabled={busy}>
            {he.search.suggestion.action}
          </button>
        </div>
      )}
      <form className="card stack search-form" onSubmit={onSubmit}>
        <h1>{he.search.title}</h1>
        <div className="row">
          <button type="button" className="secondary" onClick={() => void calculateArrival()} disabled={routeBusy}>
            {routeBusy ? he.common.loading : he.search.calculateArrival}
          </button>
        </div>
        {routeError && <p className="error" role="status">{routeError}</p>}
        <label>
          {he.search.destination}
          <AddressInput
            value={form.destinationLabel}
            onChange={handleDestinationChange}
            placeholder={he.search.addressPlaceholder}
          />
        </label>
        <ArrivalTimeField
          departureAt={form.departureAt}
          arrivalAt={form.arrivalAt}
          arrivalIsManual={form.arrivalIsManual}
          exitAt={form.exitAt}
          onDepartureChange={handleDepartureChange}
          onArrivalChange={handleArrivalChange}
          onExitChange={handleExitChange}
        />
        <fieldset>
          <legend>{he.search.parkingKind}</legend>
          {(["public", "private", "both"] as ParkingKind[]).map((kind) => (
            <label key={kind}>
              <input
                type="radio"
                name="parkingKind"
                value={kind}
                checked={form.parkingKind === kind}
                onChange={() => {
                  invalidateSearch();
                  setForm((f) => ({ ...f, parkingKind: kind }));
                }}
              />
              {he.parkingKind[kind]}
            </label>
          ))}
        </fieldset>
        <div className="row">
          <label>
            {he.search.radius}
            <input
              type="number"
              min="100"
              max="5000"
              step="100"
              required
              value={form.radiusM}
              onChange={(e) => {
                invalidateSearch();
                setForm((f) => ({ ...f, radiusM: Number(e.target.value) }));
              }}
            />
          </label>
          <label>
            {he.search.maxPrice}
            <input
              type="number"
              min="0"
              step="1"
              value={form.maxPrice}
              onChange={(e) => {
                invalidateSearch();
                setForm((f) => ({ ...f, maxPrice: e.target.value }));
              }}
            />
          </label>
        </div>
        <button type="submit" disabled={busy}>
          {busy ? he.search.searching : he.search.submit}
        </button>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <p className="muted small">{he.search.mapHint}</p>
      </form>
      <RoutinesPanel routines={routines} onChange={setRoutines} picked={picked} loadError={routinesError} />
      </div>

      <div className="map-col">
        <Map
          center={dest ? [dest.lat, dest.lon] : TEL_AVIV_CENTER}
          markers={markers}
          pin={dest}
          selectedId={selected}
          onMarkerClick={setSelected}
          onMapClick={handleMapClick}
        />
        <ul className="legend" aria-label="מקרא">
          {(
            [
              ["AVAILABLE", he.search.legend.available],
              ["LIMITED", he.search.legend.limited],
              ["FULL", he.search.legend.full],
              ["UNKNOWN", he.search.legend.unknown],
              ["PRIVATE", he.search.legend.private],
            ] as const
          ).map(([k, label]) => (
            <li key={k}>
              <span className="dot" style={{ background: MARKER_COLORS[k] }} /> {label}
            </li>
          ))}
        </ul>
      </div>

      {results && (
        <div className="results">
          {(results.lotsFailed || results.listingsFailed) && (
            <p className="warning" role="alert">
              {results.lotsFailed ? he.search.partialLots : he.search.partialListings}
            </p>
          )}
          {results.parkingKind !== "private" && results.lots !== null && (
            <section>
              <h2>{he.search.topLotsHeading}</h2>
              {topLots !== null && topLots.length === 0 && <p className="muted">{he.search.noLots}</p>}
              <div className="cards">
                {(topLots ?? []).map((l) => (
                  <div key={l.id}>
                    <LotCard lot={l} selected={selected === `lot:${l.id}`} />
                    <button type="button" className="secondary" onClick={() => void calculatePrice(l.id)} disabled={quoteBusy !== null}>
                      {quoteBusy === l.id ? he.common.loading : he.search.calculatePrice}
                    </button>
                    {visibleQuote?.lotId === l.id && (
                      <p role="status" data-testid={`price-quote-${l.id}`}>
                        {visibleQuote.status === "exact"
                          && visibleQuote.totalAgorot !== null
                          ? `${he.search.priceResult}: ${(visibleQuote.totalAgorot / 100).toFixed(2)} ${he.common.shekel}`
                          : he.search.priceUnavailable}
                      </p>
                    )}
                  </div>
                ))}
              </div>
              {quoteError && <p className="error" role="alert">{quoteError}</p>}
            </section>
          )}
          {results.parkingKind !== "public" && results.listings !== null && (
            <section>
              <h2>{he.search.listingsHeading}</h2>
              {results.listings.length === 0 && <p className="muted">{he.search.noListings}</p>}
              <div className="cards">
                {results.listings.map((l) => (
                  <ListingCard
                    key={l.id}
                    listing={l}
                    startAt={results.startAt}
                    endAt={results.endAt}
                    selected={selected === `listing:${l.id}`}
                  />
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
