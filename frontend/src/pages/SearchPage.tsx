import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { errorMessage } from "../api/client";
import { lotsApi, marketplaceApi, routinesApi } from "../api/services";
import { AddressInput } from "../components/AddressInput";
import { ArrivalTimeField } from "../components/ArrivalTimeField";
import { ComparePanel } from "../components/ComparePanel";
import { ListingCard } from "../components/ListingCard";
import { LotCard } from "../components/LotCard";
import { RoutinesPanel } from "../components/RoutinesPanel";
import { Map, MARKER_COLORS } from "../components/Map";
import type { MapMarker } from "../components/Map";
import { he } from "../i18n/he";
import { PLACES, TEL_AVIV_CENTER } from "../lib/places";
import { todaySuggestion } from "../lib/suggestion";
import { localInputToUtcIso, toLocalInput } from "../lib/time";
import type { EnrichedLot, ListingSearchItem, Lot, ParkingKind, Routine, SearchFormState } from "../types";

interface Results {
  lots: Lot[] | null; // null = that request failed
  listings: ListingSearchItem[] | null;
  startAt: string;
  endAt: string;
  parkingKind: ParkingKind;
  lotsFailed: boolean;
  listingsFailed: boolean;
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
  const [quote, setQuote] = useState<{ lotId: string; totalAgorot: number; status: string } | null>(null);
  const [quoteBusy, setQuoteBusy] = useState<string | null>(null);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  const [enriched, setEnriched] = useState<EnrichedLot[] | null>(null);
  const [compareIds, setCompareIds] = useState<Set<string>>(new Set());
  const searchSerial = useRef(0);
  const routeSerial = useRef(0);
  const quoteSerial = useRef(0);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      searchSerial.current += 1;
      routeSerial.current += 1;
      quoteSerial.current += 1;
    };
  }, []);

  function invalidatePendingSearch() {
    searchSerial.current += 1;
    setBusy(false);
    setResults(null);
    setSelected(null);
    setEnriched(null);
    setCompareIds(new Set());
    setQuote(null);
    setQuoteBusy(null);
    setQuoteError(null);
    quoteSerial.current += 1;
  }

  function invalidatePendingRoute() {
    routeSerial.current += 1;
    setRouteBusy(false);
    setRouteError(null);
  }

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
    // Default to first known place (Tel Aviv center) so the form is always usable
    return { lat: PLACES[0].lat, lon: PLACES[0].lon };
  }, [form.destinationLat, form.destinationLon, picked]);

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (form.destinationLabel.trim() && (form.destinationLat === null || form.destinationLon === null)) {
      setError(he.search.chooseSuggestedDestination);
      return;
    }
    void runSearch(dest, form.arrivalAt, form.exitAt, form.parkingKind, form.radiusM, form.maxPrice);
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
    setRouteBusy(true);
    setRouteError(null);
    const requestSerial = ++routeSerial.current;
    const requestDestination = { lat: dest.lat, lon: dest.lon };
    const requestDeparture = form.departureAt;
    let locationResolved = false;
    try {
      const position = await new Promise<GeolocationPosition>((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(resolve, reject, { timeout: 10000, maximumAge: 0 }),
      );
      locationResolved = true;
      if (!mountedRef.current || requestSerial !== routeSerial.current) return;
      const origin = { lat: position.coords.latitude, lon: position.coords.longitude };
      const route = await lotsApi.drivingEta(origin, requestDestination, localInputToUtcIso(requestDeparture));
      if (requestSerial !== routeSerial.current) return;
      setForm((current) => current.arrivalIsManual ? current : {
        ...current,
        arrivalAt: toLocalInput(new Date(route.arrival_at)),
      });
    } catch {
      if (requestSerial !== routeSerial.current) return;
      setRouteError(locationResolved ? he.search.routeUnavailable : he.search.locationUnavailable);
    } finally {
      if (mountedRef.current && requestSerial === routeSerial.current) setRouteBusy(false);
    }
  }

  function applySuggestion() {
    if (!suggestion || busy) return;
    invalidatePendingRoute();
    invalidatePendingSearch();
    const target = { lat: suggestion.routine.destination_lat, lon: suggestion.routine.destination_lon };
    setPicked(target);
    // Preserve the existing parking duration; bump exitAt if the suggestion arrival falls
    // at or after the current exit time (stale-closure guard: compute new exitAt here rather
    // than relying on the form state read inside runSearch's closure).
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
    void runSearch(target, suggestion.when, newExitAt, form.parkingKind, form.radiusM, form.maxPrice);
  }

  async function runSearch(
    target: { lat: number; lon: number },
    arrivalLocal: string,
    exitLocal: string,
    parkingKind: ParkingKind,
    radiusM = form.radiusM,
    maxPrice = form.maxPrice,
  ) {
    // Validate exit time is after arrival time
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

    invalidatePendingSearch();
    const serial = searchSerial.current;
    setBusy(true);
    setError(null);
    setSelected(null);
    const startAt = localInputToUtcIso(arrivalLocal);
    const endAt = localInputToUtcIso(exitLocal);
    const base = {
      lat: target.lat,
      lon: target.lon,
      radius_m: radiusM,
      // Search currently supports private cars only; keep this fixed until
      // other vehicle compatibility rules are implemented end to end.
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
            ...(maxPrice !== "" ? { max_price: Number(maxPrice) } : {}),
          })
        : Promise.resolve(null as ListingSearchItem[] | null),
    ]);
    if (!mountedRef.current || serial !== searchSerial.current) return;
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
    });
    if (shouldSearchLots && lots && lots.length > 0) {
      const durationMin = Math.max(1, Math.round((exitMs - arrivalMs) / 60_000));
      const visibleIds = new Set(lots.slice(0, 3).map((lot) => lot.id));
      void lotsApi
        .searchEnriched({ ...base, at: startAt, duration_minutes: durationMin })
        .then((r) => {
          if (mountedRef.current && serial === searchSerial.current) {
            setEnriched(r.results.filter((entry) => visibleIds.has(entry.lot.id)));
          }
        })
        .catch(() => {});
    }
  }

  const topLots = useMemo(() => results?.lots?.slice(0, 3) ?? null, [results?.lots]);

  const enrichedIndex = useMemo(() => {
    const idx: Record<string, EnrichedLot> = {};
    if (enriched) for (const e of enriched) idx[e.lot.id] = e;
    return idx;
  }, [enriched]);

  function toggleCompare(lotId: string) {
    setCompareIds((prev) => {
      const next = new Set(prev);
      if (next.has(lotId)) {
        next.delete(lotId);
      } else if (next.size < 4) {
        next.add(lotId);
      }
      return next;
    });
  }

  const compareItems = useMemo(
    () => Array.from(compareIds).map((id) => enrichedIndex[id]).filter((e): e is EnrichedLot => !!e),
    [compareIds, enrichedIndex],
  );

  async function calculatePrice(lotId: string) {
    if (!results || quoteBusy) return;
    const requestQuoteSerial = ++quoteSerial.current;
    const requestSearchSerial = searchSerial.current;
    const requestStartAt = results.startAt;
    const requestEndAt = results.endAt;
    setQuoteBusy(lotId);
    setQuoteError(null);
    try {
      const result = await lotsApi.quote({
        lotOrListingId: lotId,
        arrivalAt: requestStartAt,
        exitAt: requestEndAt,
      });
      if (
        mountedRef.current &&
        requestQuoteSerial === quoteSerial.current &&
        requestSearchSerial === searchSerial.current &&
        results.lots?.some((lot) => lot.id === lotId)
      ) {
        setQuote({ lotId, totalAgorot: result.totalAgorot, status: result.calculationStatus });
      }
    } catch (reason) {
      if (mountedRef.current && requestQuoteSerial === quoteSerial.current && requestSearchSerial === searchSerial.current) {
        setQuoteError(errorMessage(reason));
      }
    } finally {
      if (mountedRef.current && requestQuoteSerial === quoteSerial.current) setQuoteBusy(null);
    }
  }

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
            onChange={(label, coords) => {
              invalidatePendingSearch();
              invalidatePendingRoute();
              setError(null);
              setForm((f) => ({
                ...f,
                destinationLabel: label,
                destinationLat: coords?.lat ?? null,
                destinationLon: coords?.lon ?? null,
              }));
              setPicked(coords);
            }}
            placeholder={he.search.addressPlaceholder}
          />
        </label>
        <ArrivalTimeField
          departureAt={form.departureAt}
          arrivalAt={form.arrivalAt}
          arrivalIsManual={form.arrivalIsManual}
          exitAt={form.exitAt}
          onDepartureChange={(v) => {
            invalidatePendingRoute();
            invalidatePendingSearch();
            setForm((f) => ({
              ...f,
              departureAt: v,
              arrivalAt: f.arrivalIsManual ? f.arrivalAt : v,
            }));
          }}
          onArrivalChange={(v, isManual) => {
            invalidatePendingSearch();
            setForm((f) => ({
              ...f,
              arrivalAt: isManual ? v : f.departureAt,
              arrivalIsManual: isManual,
            }));
          }}
          onExitChange={(v) => {
            invalidatePendingSearch();
            setForm((f) => ({ ...f, exitAt: v }));
          }}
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
                  invalidatePendingSearch();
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
                invalidatePendingSearch();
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
                invalidatePendingSearch();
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
          onMapClick={(lat, lon) => {
            invalidatePendingSearch();
            invalidatePendingRoute();
            setError(null);
            setPicked({ lat, lon });
            setForm((f) => ({ ...f, destinationLabel: "", destinationLat: lat, destinationLon: lon }));
          }}
        />
        <ul className="legend" aria-label="\u05de\u05e7\u05e8\u05d0">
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
                {(topLots ?? []).map((l) => {
                  const e = enrichedIndex[l.id];
                  return (
                    <div key={l.id}>
                      <LotCard
                        lot={l}
                        selected={selected === `lot:${l.id}`}
                        walking={e?.walking}
                        price={e?.price}
                        onCompare={() => toggleCompare(l.id)}
                        isCompared={compareIds.has(l.id)}
                      />
                      {!e && (
                        <>
                          <button type="button" className="secondary" onClick={() => void calculatePrice(l.id)} disabled={quoteBusy !== null}>
                            {quoteBusy === l.id ? he.common.loading : he.search.calculatePrice}
                          </button>
                          {quote?.lotId === l.id && (
                            <p role="status" data-testid={`price-quote-${l.id}`}>
                              {quote.status === "exact"
                                ? `${he.search.priceResult}: ${(quote.totalAgorot / 100).toFixed(2)} ${he.common.shekel}`
                                : he.search.priceUnavailable}
                            </p>
                          )}
                        </>
                      )}
                    </div>
                  );
                })}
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
          <ComparePanel
            items={compareItems}
            onRemove={(id) => toggleCompare(id)}
            onClear={() => setCompareIds(new Set())}
          />
        </div>
      )}
    </div>
  );
}
