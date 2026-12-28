/**
 * Just4Park search page (the home page).
 *
 * The driver sets a destination, a starting point and the times (or speaks a request). The
 * page then searches public lots and private listings, calculates the route and arrival time
 * when needed, and shows the ranked results on the map and in a list.
 *
 * Reliability: a duplicate search that is already running is ignored, answers that arrive
 * after a newer request are dropped, and the two searches run together with
 * Promise.allSettled, so one failing source does not hide the results of the other.
 *
 * Flow: SearchPage -> api/services.ts -> backend services. The page does not read PostgreSQL
 * or S3 itself.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { availabilityTier } from "../lib/availabilityTier";
import type { FormEvent } from "react";
import { errorMessage } from "../api/client";
import { lotsApi, marketplaceApi, savedLocationsApi } from "../api/services";
import type { RecommendedLot } from "../api/services";
import { AddressInput } from "../components/AddressInput";
import { useNavigate } from "react-router-dom";
import { navigateUrl } from "../lib/places";
import { VoiceSearchPanel, type FollowUpOutcome, type VoiceDestination, type VoicePrefs } from "../components/VoiceSearchPanel";
import { voiceHe } from "../lib/voice";
import type { PlacePoint } from "../lib/voiceResolution";
import { OtherPlaces } from "../components/OtherPlaces";
import type { FollowUpIntent, SortPreference } from "../lib/voiceFollowUp";
import { formatParkingPriceShort } from "../lib/parkingPresentation";
import { summarizeBudget } from "../lib/voiceBudget";
import { ArrivalTimeField } from "../components/ArrivalTimeField";
import { ListingCard } from "../components/ListingCard";
import { ListingCover } from "../components/ListingCover";
import { Map, MARKER_COLORS } from "../components/Map";
import type { MapMarker, MapPolyline } from "../components/Map";
import { OriginSelector } from "../components/OriginSelector";
import type { OriginCoords } from "../components/OriginSelector";
import { PrivateParkingCard } from "../components/PrivateParkingCard";
import { LotComparePanel } from "../components/LotComparePanel";
import { RecommendedLotCard } from "../components/RecommendedLotCard";
import { useAuth } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import { forecastLabel } from "../lib/forecastLabel";
import { currentOccupancyLabel } from "../lib/currentOccupancy";
import { formatParkingPrice } from "../lib/parkingPresentation";
import { getCurrentPosition, getCurrentPositionWithRetry, isGeoError } from "../lib/geolocation";
import type { GeoResult } from "../lib/geolocation";
import { geoErrorLabel, originFromPosition } from "../lib/originFromPosition";
import type { NavigationResult, NavigationStatus } from "../lib/navigation-state";
import {
  abortInflight,
  classifyNavigationError,
  etaRequestKey,
  getNavigationDiagnostic,
  getInflight,
  removeInflight,
  setInflight,
} from "../lib/navigation-state";
import { TEL_AVIV_CENTER } from "../lib/places";
import { localInputToUtcIso, toLocalInput } from "../lib/time";
import { arrivalFromTime, isNextDay, toTimeValue } from "../lib/timeOfDay";
import type { ListingSearchItem, ParkingKind, SavedLocation, SearchFormState } from "../types";

/** Everything a search found: public lots, private listings, the times used, and which sources failed. */
interface Results {
  /** Ranked public lots, or null when public lots were not searched. */
  recommendations: RecommendedLot[] | null;
  /** Lots whose price is unknown, offered as alternatives. */
  unknownPriceAlternatives: RecommendedLot[];
  /** Notes about data the server could not provide (for example no route). */
  v2Degradations: string[];
  /** Private listings, or null when they were not searched. */
  listings: ListingSearchItem[] | null;
  /** Parking start used (UTC ISO). */
  startAt: string;
  /** Parking end used (UTC ISO). */
  endAt: string;
  /** Parking duration used, in minutes. */
  durationMinutes: number;
  /** The exit time when it was fixed by the user, otherwise null. */
  fixedExitAt: string | null;
  /** Which kinds of parking were requested. */
  parkingKind: ParkingKind;
  /** True when the public-lots search failed. */
  lotsFailed: boolean;
  /** True when the private-listings search failed. */
  listingsFailed: boolean;
  /** Private parking was requested but not searched: the arrival time is unconfirmed. */
  arrivalUnconfirmed: boolean;
}

/** A trip asked for by voice: running, or finished with the results it found. */
type VoiceTrip = {
  notes: string[];
  /** Other places of the same name, each a tap away with the same preferences. */
  others: { places: PlacePoint[]; pick: (place: PlacePoint) => void };
} & ({ phase: "searching"; name: string } | { phase: "done"; text: string; results: Results });

/** Default parking duration, in minutes. */
const DEFAULT_DURATION_MINUTES = 120;
// A search improves with a position and a route, but the driver gets results without them after this long.
/** How long (ms) a search waits for the position and route before going on without them. */
const MAX_WAIT_MS = 4000;

/** Resolves with the pending result, or with null if it takes longer than MAX_WAIT_MS. */
function withinWait<T>(pending: Promise<T | null>): Promise<T | null> {
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(null), MAX_WAIT_MS);
    void pending.then((value) => { clearTimeout(timer); resolve(value); });
  });
}

/** The requested sources that did not answer, in words for the driver. Without them "nothing found" is not true. */
function missingSources(found: Results): string[] {
  const missing: string[] = [];
  if (found.lotsFailed) missing.push(voiceHe.lotsNotChecked);
  if (found.listingsFailed) missing.push(voiceHe.privateNotChecked);
  if (found.arrivalUnconfirmed) missing.push(voiceHe.privateNeedsArrival);
  return missing;
}

/** The exit time (local input value) for an arrival plus a duration in minutes; empty when there is no arrival. */
function computeExitAt(arrivalAt: string, durationMinutes: number): string {
  if (!arrivalAt) return "";
  const ms = new Date(localInputToUtcIso(arrivalAt)).getTime() + durationMinutes * 60_000;
  return toLocalInput(new Date(ms));
}

/** The search form at page load: departing now, 2 hours, 800 m radius, public and private parking. */
function initialFormState(): SearchFormState {
  const now = new Date();
  const departureAt = toLocalInput(now);
  const exitAt = toLocalInput(new Date(now.getTime() + DEFAULT_DURATION_MINUTES * 60_000));
  return {
    destinationLabel: "",
    destinationLat: null,
    destinationLon: null,
    departureAt,
    arrivalAt: departureAt,
    arrivalIsManual: false,
    exitTimeFixed: false,
    exitAt,
    durationMinutes: DEFAULT_DURATION_MINUTES,
    radiusM: 800,
    maxWalkingDistanceM: null,
    parkingKind: "both",
  };
}

/** Hebrew message that explains why the route could not be calculated. */
function navigationStatusMessage(status: NavigationStatus): string {
  switch (status) {
    case "budget_exhausted": return he.search.routeBudgetExhausted;
    case "rate_limited": return he.search.routeRateLimited;
    case "authentication_failure": return he.search.routeAuthFailure;
    case "provider_timeout": return he.search.routeTimeout;
    case "invalid_input": return he.search.routeInvalidInput;
    default: return he.search.routeUnavailable;
  }
}

/** Return an automatic (not manually entered) arrival to its unresolved placeholder. */
function resetAutoArrival(form: SearchFormState): SearchFormState {
  if (form.arrivalIsManual || form.arrivalAt === form.departureAt) return form;
  return {
    ...form,
    arrivalAt: form.departureAt,
    exitAt: form.exitTimeFixed ? form.exitAt : computeExitAt(form.departureAt, form.durationMinutes),
  };
}

/** Only hours are shown, so a manual arrival hour is always the first one at or after the departure. */
function withDeparture(form: SearchFormState, departureAt: string): SearchFormState {
  const arrivalAt = form.arrivalIsManual ? arrivalFromTime(toTimeValue(form.arrivalAt), departureAt) : departureAt;
  return {
    ...form,
    departureAt,
    arrivalAt,
    exitAt: form.exitTimeFixed ? form.exitAt : computeExitAt(arrivalAt, form.durationMinutes),
  };
}

/** What a map click sets: the starting point or the destination. */
type MapPinTarget = "origin" | "destination";
/** How the lot list can be ordered. */
type LotSortKey = "recommended" | "availability" | "walkDistance" | "walking" | "driving" | "price";

// Voice follow-ups only make sense for a short while after the results were shown.
const VOICE_CONTEXT_TTL_MS = 10 * 60_000;

/** Same validity rules as the price shown on the card; unknown prices go last. */
function knownPrice(lot: RecommendedLot): number {
  return formatParkingPriceShort(lot) === he.lot.unknownCost ? Infinity : lot.price.total_agorot ?? Infinity;
}

/** Private parking has no route or forecast, so only the price and the distance can order it. */
function sortListings(listings: ListingSearchItem[], key: LotSortKey): ListingSearchItem[] {
  if (key === "price") return [...listings].sort((a, b) => Number(a.total) - Number(b.total));
  if (key === "walkDistance") return [...listings].sort((a, b) => a.distance_m - b.distance_m);
  return listings;
}

/** What to tell the driver about the order they asked for: nothing when there are no results to order. */
function sortNote(found: Results, by: SortPreference): string | null {
  const lots = found.recommendations ?? [];
  if (lots.length === 0) return found.listings?.length ? voiceHe.sortedNote[by] : null;
  const isKnown = lots.some((lot) => (by === "price" ? knownPrice(lot) !== Infinity : lot.walking.distance_meters != null));
  return isKnown ? voiceHe.sortedNote[by] : voiceHe.notSorted(by);
}

/** Orders the lots by the chosen key (the server's order for "recommended"); missing values go last. */
function sortLots(lots: RecommendedLot[], key: LotSortKey): RecommendedLot[] {
  if (key === "recommended") return lots;
  const sorted = lots.map((lot, index) => ({ lot, index }));
  sorted.sort(({ lot: a, index: ai }, { lot: b, index: bi }) => {
    if (key === "availability") {
      const tierDifference = availabilityTier(a) - availabilityTier(b);
      if (tierDifference !== 0) return tierDifference;
      const ap = a.arrival_prediction?.validated_for_production ? a.arrival_prediction.availability_probability ?? -1 : -1;
      const bp = b.arrival_prediction?.validated_for_production ? b.arrival_prediction.availability_probability ?? -1 : -1;
      return bp - ap;
    }
    if (key === "price") {
      return knownPrice(a) - knownPrice(b) || ai - bi;
    }
    if (key === "walking") {
      const aw = a.walking.duration_seconds ?? Infinity;
      const bw = b.walking.duration_seconds ?? Infinity;
      return aw - bw;
    }
    if (key === "walkDistance") {
      const ad = a.walking.distance_meters ?? Infinity;
      const bd = b.walking.distance_meters ?? Infinity;
      return ad - bd || ai - bi;
    }
    const ad = a.driving.duration_seconds ?? Infinity;
    const bd = b.driving.duration_seconds ?? Infinity;
    return ad - bd || ai - bi;
  });
  return sorted.map(({ lot }) => lot);
}

/**
 * Home page: find parking. The driver sets a destination, origin and times (or speaks a request),
 * and the page searches public lots and private listings, calculates the route and arrival,
 * and shows ranked results on the map and in a list, with sorting, comparison and booking links.
 */
export function SearchPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState<SearchFormState>(initialFormState);
  const [departNow, setDepartNow] = useState(true);
  const [origin, setOriginRaw] = useState<OriginCoords | null>(null);
  const setOrigin = (o: OriginCoords | null) => {
    invalidatePendingRoute();
    invalidatePendingSearch();
    setOriginRaw(o);
  };
  const [mapPinTarget, setMapPinTarget] = useState<MapPinTarget | null>(null);
  const [pendingPin, setPendingPin] = useState<{ lat: number; lon: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [results, setResults] = useState<Results | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [walkingRouteId, setWalkingRouteId] = useState<string | null>(null);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [showAllLots, setShowAllLots] = useState(false);
  const [sortBy, setSortBy] = useState<LotSortKey>("recommended");
  const [savedLocations, setSavedLocations] = useState<SavedLocation[]>([]);
  const [routeBusy, setRouteBusy] = useState(false);
  const [routeError, setRouteError] = useState<string | null>(null);
  const [routeDiagnostic, setRouteDiagnostic] = useState<string | null>(null);
  // Stale-request guard: only the most recent search can update state.
  const searchSerialRef = useRef(0);
  // Closes the gap before React commits `busy` after a submit event.
  const activeSearchKeysRef = useRef(new Set<string>());
  // Stale-request guard for ETA calculations.
  const etaSerialRef = useRef(0);
  // Stale-request guard for GPS acquisition.
  const gpsSerialRef = useRef(0);
  const activeEtaKeyRef = useRef<string | null>(null);
  // One action that locates, routes and searches in a row. Any other change to the search ends it.
  const flowRef = useRef({ id: 0, active: false });
  // An arrival that was only spoken belongs to that trip, unlike one the driver entered.
  const spokenArrivalRef = useRef<string | null>(null);
  const [voiceTrip, setVoiceTrip] = useState<VoiceTrip | null>(null);
  const [voiceCancelSignal, setVoiceCancelSignal] = useState(0);
  const [eta, setEta] = useState<NavigationResult | null>(null);
  const [navStatus, setNavStatus] = useState<NavigationStatus>("idle");
  const mountedRef = useRef(true);
  const latestFormRef = useRef(form);
  latestFormRef.current = form;
  const latestOriginRef = useRef(origin);
  latestOriginRef.current = origin;

  useEffect(() => {
    mountedRef.current = true;
    const searchSerial = searchSerialRef;
    const etaSerial = etaSerialRef;
    const gpsSerial = gpsSerialRef;
    const activeEtaKey = activeEtaKeyRef;
    const flow = flowRef;
    return () => {
      mountedRef.current = false;
      searchSerial.current++;
      etaSerial.current++;
      gpsSerial.current++;
      flow.current = { id: flow.current.id + 1, active: false };
      if (activeEtaKey.current) abortInflight(activeEtaKey.current);
    };
  }, []);

  /** Start a locate-route-search flow. The returned check turns false once anything newer replaced it. */
  function beginFlow() {
    const id = flowRef.current.id + 1;
    flowRef.current = { id, active: true };
    return () => flowRef.current.id === id;
  }

  /** Ends the current locate-route-search flow. */
  function endFlow() {
    flowRef.current = { id: flowRef.current.id + 1, active: false };
  }

  /** Cancels any running search or voice trip and clears the results. */
  function invalidatePendingSearch() {
    endFlow();
    setVoiceTrip(null);
    clearSearch();
  }

  /** Drops the results and selections, and ignores any search that is still running. */
  function clearSearch() {
    searchSerialRef.current++;
    // Abandoned requests must stop deduping: without this an identical resubmit is dropped and
    // the driver is left with no results and no error while the stale response is discarded.
    activeSearchKeysRef.current.clear();
    setBusy(false);
    setResults(null);
    setSelected(null);
    setWalkingRouteId(null);
    setCompareIds([]);
    setError(null);
  }

  // Follow-up voice context = the live results. It dies with them (new search, changed destination,
  // logout) and after a timeout, so "the first one" can never refer to something stale.
  const [voiceContextExpired, setVoiceContextExpired] = useState(false);
  const [voiceBudget, setVoiceBudget] = useState<number | null>(null);
  useEffect(() => {
    setVoiceContextExpired(false);
    if (!results) return;
    const timer = setTimeout(() => setVoiceContextExpired(true), VOICE_CONTEXT_TTL_MS);
    return () => clearTimeout(timer);
  }, [results]);
  const lastUserIdRef = useRef(user?.id ?? null);
  useEffect(() => {
    const previous = lastUserIdRef.current;
    lastUserIdRef.current = user?.id ?? null;
    if (previous !== null && previous !== (user?.id ?? null)) invalidatePendingSearch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id]);
  const voiceFollowUpEnabled = results !== null && !voiceContextExpired;

  /** Applies a voice follow-up (select first, ask price, sort cheaper or closer) to the current results. */
  function handleVoiceFollowUp(intent: FollowUpIntent): FollowUpOutcome {
    if (!results || voiceContextExpired) return { message: voiceHe.noContext };
    const lots = results.recommendations ?? [];
    const selectedLot = selected?.startsWith("lot:") ? lots.find((l) => `lot:${l.lot_id}` === selected) : undefined;
    switch (intent) {
      case "select_first": {
        const first = sortLots(lots, sortBy).slice(0, showAllLots ? undefined : 3)[0];
        if (!first) return { message: voiceHe.noLots };
        setSelected(`lot:${first.lot_id}`);
        return { message: voiceHe.selectedLot(first.name) };
      }
      case "ask_price":
        return selectedLot
          ? { message: voiceHe.lotPrice(selectedLot.name, formatParkingPriceShort(selectedLot)) }
          : { message: voiceHe.chooseLotFirst };
      case "sort_cheaper":
        if (lots.length === 0) return { message: voiceHe.noLots };
        setSortBy("price");
        return { message: voiceHe.sortedByPrice };
      case "sort_closer":
        if (lots.length === 0) return { message: voiceHe.noLots };
        setSortBy("walkDistance");
        return { message: voiceHe.sortedByDistance };
      case "navigate":
        return selectedLot
          ? {
              message: voiceHe.selectedLot(selectedLot.name),
              action: {
                label: voiceHe.openNavigation,
                run: () => window.open(navigateUrl(selectedLot.lat, selectedLot.lon), "_blank", "noopener,noreferrer"),
              },
            }
          : { message: voiceHe.chooseLotFirst };
      case "show_private":
        if (!confirmedDest) return { message: voiceHe.needDestination };
        setForm((f) => ({ ...f, parkingKind: "private" }));
        void runSearch(
          confirmedDest, form.departureAt, form.arrivalAt, form.exitAt, "private", origin,
          form.exitTimeFixed, arrivalConfirmed, form.arrivalIsManual, { ...form, parkingKind: "private" },
        );
        return { message: voiceHe.searchingPrivate };
      case "open_bookings":
        return { message: voiceHe.openBookings, action: { label: voiceHe.openBookings, run: () => navigate("/bookings") } };
    }
  }

  /** Cancels a route calculation that is still running. */
  function invalidatePendingRoute() {
    if (activeEtaKeyRef.current) abortInflight(activeEtaKeyRef.current);
    activeEtaKeyRef.current = null;
    etaSerialRef.current++;
    gpsSerialRef.current++;
    setRouteBusy(false);
    setRouteError(null);
    setEta(null);
    setNavStatus("idle");
    setForm(resetAutoArrival);
  }

  useEffect(() => {
    setSavedLocations([]);
    if (!user) return;
    let cancelled = false;
    savedLocationsApi
      .list()
      .then((r) => {
        if (!cancelled) {
          setSavedLocations(r);
        }
      })
      .catch(() => {
      });
    return () => { cancelled = true; };
  }, [user]);

  // Destination is confirmed only when coords are set
  const confirmedDest = useMemo(() => {
    if (form.destinationLat !== null && form.destinationLon !== null) {
      return { lat: form.destinationLat, lon: form.destinationLon };
    }
    return null;
  }, [form.destinationLat, form.destinationLon]);

  const routeDeparture = departNow ? "now" : form.departureAt;
  const currentEtaKey = origin && confirmedDest ? etaRequestKey(origin, confirmedDest, routeDeparture) : "";
  const latestEtaKeyRef = useRef(currentEtaKey);
  latestEtaKeyRef.current = currentEtaKey;
  const arrivalConfirmed =
    form.arrivalIsManual || (eta?.key === currentEtaKey && eta.arrivalAt === form.arrivalAt);
  const arrivalConfirmedRef = useRef(arrivalConfirmed);
  arrivalConfirmedRef.current = arrivalConfirmed;

  /** Starts picking the origin or destination on the map. */
  function startMapSelection(target: MapPinTarget) {
    setMapPinTarget(target);
    setPendingPin(null);
  }

  /** Stops picking on the map and drops the pending point. */
  function cancelMapSelection() {
    setMapPinTarget(null);
    setPendingPin(null);
  }

  /** Applies the picked map point as the origin or the destination. */
  function confirmMapSelection() {
    if (!pendingPin || !mapPinTarget) return;
    setVoiceCancelSignal((n) => n + 1);
    if (mapPinTarget === "origin") {
      setOrigin({ ...pendingPin, label: he.origin.mapPinSet });
    } else {
      invalidatePendingRoute();
      invalidatePendingSearch();
      setForm((f) => ({
        ...f,
        destinationLabel: he.search.pickOnMap,
        destinationLat: pendingPin.lat,
        destinationLon: pendingPin.lon,
      }));
    }
    setError(null);
    cancelMapSelection();
  }

  // Map center falls back to Tel Aviv but is NOT used as a search destination
  const mapCenter: [number, number] = confirmedDest
    ? [confirmedDest.lat, confirmedDest.lon]
    : TEL_AVIV_CENTER;

  /**
   * Gets the driving time and arrival from the server. Identical requests share one call, and
   * a result that is no longer current is dropped. Returns null on failure.
   */
  async function fetchEta(
    loc: { lat: number; lon: number },
    dest: { lat: number; lon: number },
    departureLocal: string,
  ): Promise<NavigationResult | null> {
    const serial = ++etaSerialRef.current;
    const key = etaRequestKey(loc, dest, departureLocal);
    latestEtaKeyRef.current = key;
    const isStale = () =>
      !mountedRef.current || etaSerialRef.current !== serial || latestEtaKeyRef.current !== key;

    // In-flight deduplication: if we already have a pending request for the same key, join it
    const existing = getInflight(key);
    if (existing && !existing.aborted) {
      activeEtaKeyRef.current = key;
      setRouteBusy(true);
      setRouteError(null);
      setRouteDiagnostic(null);
      setNavStatus("calculating");
      try {
        const result = existing.promise;
        const nav = await result;
        if (isStale()) return null;
        applyEtaResult(nav);
        return nav;
      } catch (err) {
        if (isStale()) return null;
        handleEtaError(err);
        return null;
      } finally {
        if (etaSerialRef.current === serial && activeEtaKeyRef.current === key) {
          activeEtaKeyRef.current = null;
        }
        if (etaSerialRef.current === serial) setRouteBusy(false);
      }
    }

    setRouteBusy(true);
    setRouteError(null);
    setRouteDiagnostic(null);
    setNavStatus("calculating");

    const requestedNow = departureLocal === "now";
    const requestStartedAt = new Date();
    const controller = new AbortController();
    activeEtaKeyRef.current = key;
    const promise = lotsApi.drivingEta(
      loc,
      dest,
      requestedNow ? undefined : localInputToUtcIso(departureLocal),
      controller.signal,
    ).then(
      (route): NavigationResult => ({
        status: "success",
        key,
        arrivalAt: toLocalInput(new Date(route.arrival_at)),
        departureAt: requestedNow ? toLocalInput(new Date(route.departure_at ?? requestStartedAt.toISOString())) : undefined,
        durationSeconds: route.duration_seconds,
        source: (route as Record<string, unknown>).source as string ?? "unknown",
        computedAt: (route as Record<string, unknown>).computed_at as string ?? new Date().toISOString(),
        trafficAvailable: (route as Record<string, unknown>).traffic_data_available as boolean ?? false,
      }),
    );
    const entry = { promise, controller, aborted: false };
    setInflight(key, entry);

    try {
      const nav = await promise;
      if (isStale()) return null;
      applyEtaResult(nav);
      return nav;
    } catch (err) {
      if (isStale()) return null;
      handleEtaError(err);
      return null;
    } finally {
      removeInflight(key, entry);
      if (etaSerialRef.current === serial && activeEtaKeyRef.current === key) {
        activeEtaKeyRef.current = null;
      }
      if (etaSerialRef.current === serial) setRouteBusy(false);
    }
  }

  /** Uses a calculated route: sets the arrival (unless typed by hand) and the exit time. */
  function applyEtaResult(nav: NavigationResult) {
    // Not a change made by the driver, so a search that is running or already has results stays.
    setEta(nav);
    setNavStatus("success");
    setRouteError(null);
    setRouteDiagnostic(null);
    setForm((current) => {
      if (current.arrivalIsManual) return { ...current, departureAt: nav.departureAt ?? current.departureAt };
      return {
        ...current,
        departureAt: nav.departureAt ?? current.departureAt,
        arrivalAt: nav.arrivalAt,
        exitAt: current.exitTimeFixed ? current.exitAt : computeExitAt(nav.arrivalAt, current.durationMinutes),
      };
    });
  }

  /** Shows why the route failed and returns the arrival to its placeholder. */
  function handleEtaError(err: unknown) {
    const errorStatus = classifyNavigationError(err);
    setNavStatus(errorStatus);
    setEta(null);
    setForm(resetAutoArrival);
    setRouteError(navigationStatusMessage(errorStatus));
    setRouteDiagnostic(getNavigationDiagnostic(err));
  }

  /** "Calculate arrival": uses the chosen origin, or the device position, to get the route and the arrival time. */
  async function calculateArrival() {
    if (routeBusy) return;
    if (form.destinationLabel.trim() && confirmedDest === null) {
      setRouteError(he.search.chooseSuggestedDestination);
      return;
    }
    // Use existing origin coords (from GPS, map pin, or saved location) if available
    const loc = origin ? { lat: origin.lat, lon: origin.lon } : null;
    if (loc && confirmedDest) {
      await fetchEta(loc, confirmedDest, routeDeparture);
      return;
    }
    // Fall back to GPS via shared geolocation module
    const gpsSerial = ++gpsSerialRef.current;
    setRouteBusy(true);
    setRouteError(null);
    try {
      const pos = await getCurrentPositionWithRetry();
      if (gpsSerialRef.current !== gpsSerial) return;
      if (!Number.isFinite(pos.lat) || !Number.isFinite(pos.lon)) {
        setRouteError(he.search.locationUnavailable);
        setRouteBusy(false);
        return;
      }
      if (pos.lat < -90 || pos.lat > 90 || pos.lon < -180 || pos.lon > 180) {
        setRouteError(he.search.locationUnavailable);
        setRouteBusy(false);
        return;
      }
      const gps = { lat: pos.lat, lon: pos.lon };
      // The driver may have searched in the meantime; those results stay.
      setOriginRaw({ ...gps, label: he.origin.currentLocation, fromGps: true, accuracyM: pos.accuracyM });
      if (confirmedDest) {
        await fetchEta(gps, confirmedDest, routeDeparture);
      } else {
        setRouteBusy(false);
      }
    } catch (err) {
      if (gpsSerialRef.current !== gpsSerial) return;
      const kind = isGeoError(err) ? err.kind : "position_unavailable";
      const msg =
        kind === "permission_denied" ? he.origin.permissionDenied
        : kind === "timeout" ? he.origin.timeout
        : kind === "insecure_context" ? he.origin.insecure
        : he.search.locationUnavailable;
      setRouteError(msg);
      setRouteBusy(false);
    }
  }

  // An ETA calculated for other inputs is no longer an arrival time for this search.
  useEffect(() => {
    if (eta && eta.key !== currentEtaKey) {
      setEta(null);
      setForm(resetAutoArrival);
    }
  }, [eta, currentEtaKey]);

  // Auto-refresh ETA when origin, destination or departure changes
  useEffect(() => {
    if (!origin || !confirmedDest || form.arrivalIsManual) return;
    // Skip if we already have a valid result for these exact inputs, or a flow is calculating it
    if (arrivalConfirmedRef.current || flowRef.current.active) return;
    const timer = setTimeout(() => {
      if (!arrivalConfirmedRef.current && !flowRef.current.active) void fetchEta(origin, confirmedDest, routeDeparture);
    }, 500);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentEtaKey, form.arrivalIsManual]);

  /** Swaps the starting point and the destination. */
  function swapOriginDest() {
    if (!confirmedDest) return;
    setVoiceCancelSignal((n) => n + 1);
    const prevOrigin = origin;
    const prevDest = { lat: confirmedDest.lat, lon: confirmedDest.lon, label: form.destinationLabel };
    setOrigin(prevDest);
    if (prevOrigin) {
      setForm((f) => ({
        ...f,
        destinationLabel: prevOrigin.label,
        destinationLat: prevOrigin.lat,
        destinationLon: prevOrigin.lon,
      }));
    } else {
      setForm((f) => ({
        ...f,
        destinationLabel: "",
        destinationLat: null,
        destinationLon: null,
      }));
    }
  }

  /** Search button: waits for a pending route if there is one, then searches. */
  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!confirmedDest || mapPinTarget !== null) {
      setError(he.search.chooseSuggestedDestination);
      return;
    }
    // The arrival is being calculated, or is about to be: private parking can only be searched with it.
    const isArrivalPending = !arrivalConfirmed && (navStatus === "idle" || navStatus === "calculating");
    if (origin && isArrivalPending) {
      void searchAfterRoute(confirmedDest, origin);
      return;
    }
    void runSearch(
      confirmedDest,
      form.departureAt,
      form.arrivalAt,
      form.exitAt,
      form.parkingKind,
      origin,
      form.exitTimeFixed,
      arrivalConfirmed,
    );
  }

  /** Wait a little for the arrival and search with it, or without it when it is late or failed. */
  async function searchAfterRoute(target: { lat: number; lon: number }, from: OriginCoords) {
    const isCurrent = beginFlow();
    setBusy(true);
    setError(null);
    try {
      const route = await withinWait(fetchEta({ lat: from.lat, lon: from.lon }, target, routeDeparture));
      if (!isCurrent()) return;
      const latest = latestFormRef.current;
      await (route
        ? searchWithRoute(latest, route, from)
        : runSearch(
            target, latest.departureAt, latest.arrivalAt, latest.exitAt, latest.parkingKind, from,
            latest.exitTimeFixed, false, false, latest,
          ));
    } finally {
      if (isCurrent()) {
        endFlow();
        setBusy(false);
      }
    }
  }

  // The whole trip from one recording: destination, current position, route, arrival, search. The panel already
  // validated the place. Returns the sentence that hands-free mode says, or null when a newer action took over.
  /** Runs the whole voice trip described above for a destination heard by voice. */
  async function searchVoiceDestination(
    place: VoiceDestination, prefs: VoicePrefs | undefined, position: Promise<GeoResult | null> | null,
  ): Promise<string | null> {
    invalidatePendingRoute();
    invalidatePendingSearch();
    const isCurrent = beginFlow();
    if (mapPinTarget === "destination") cancelMapSelection();
    setVoiceBudget(prefs?.maxPricePerHour ?? null);

    const now = toLocalInput(new Date());
    // The question about it may have stayed open until the time was over.
    const hasPassed = prefs?.arrivalAt !== undefined && prefs.arrivalAt < now;
    const spokenAt = hasPassed ? undefined : prefs?.arrivalAt;

    const latest = latestFormRef.current;
    const wasSpoken = latest.arrivalIsManual && latest.arrivalAt === spokenArrivalRef.current;
    const current = resetAutoArrival(wasSpoken || hasPassed ? { ...latest, arrivalIsManual: false } : latest);
    spokenArrivalRef.current = spokenAt ?? null;
    const minutes = prefs?.durationMinutes
      ? Math.min(1440, Math.max(15, Math.round(prefs.durationMinutes / 15) * 15))
      : current.durationMinutes;
    // The hours on screen must mean the spoken time, so a later departure set by hand gives way to it.
    const leavesNow = departNow || hasPassed
      || (spokenAt !== undefined && arrivalFromTime(toTimeValue(spokenAt), current.departureAt) !== spokenAt);
    if (leavesNow && !departNow) setDepartNow(true);
    const departureAt = leavesNow ? now : current.departureAt;
    const arrivalAt = spokenAt ?? (current.arrivalIsManual ? current.arrivalAt : departureAt);
    const exitTimeFixed = current.exitTimeFixed && (!(spokenAt || hasPassed) || current.exitAt > arrivalAt);
    const trip: SearchFormState = {
      ...current,
      destinationLabel: place.name,
      destinationLat: place.lat,
      destinationLon: place.lon,
      departureAt,
      arrivalAt,
      arrivalIsManual: current.arrivalIsManual || spokenAt !== undefined,
      durationMinutes: minutes,
      exitTimeFixed,
      exitAt: exitTimeFixed ? current.exitAt : computeExitAt(arrivalAt, minutes),
      parkingKind: prefs?.privateOnly ? "private" : "both",
    };
    setForm(trip);
    const notes = place.note ? [place.note] : [];
    if (spokenAt) notes.push(voiceHe.arrivalAt(toTimeValue(spokenAt), isNextDay(spokenAt, now)));
    if (hasPassed) notes.push(voiceHe.arrivalPassed);
    const alternatives = place.alternatives ?? [];
    const others: VoiceTrip["others"] = {
      places: alternatives,
      pick: (other) => {
        setVoiceCancelSignal((n) => n + 1);
        // The first choice stays one tap away.
        const back = { name: place.name, lat: place.lat, lon: place.lon };
        void searchVoiceRef.current(
          { ...other, alternatives: [back, ...alternatives.filter((o) => o !== other)] }, prefs, getCurrentPosition().catch(() => null),
        );
      },
    };
    setVoiceTrip({ phase: "searching", name: place.name, notes: [...notes], others });

    try {
      const pos = position ? await withinWait(position) : null;
      if (!isCurrent()) return null;
      let from = latestOriginRef.current;
      if (pos) {
        from = originFromPosition(pos);
      } else {
        // An earlier position may be far from here by now; only a starting point the driver chose still counts.
        if (from?.fromGps) from = null;
        notes.push(from ? voiceHe.locationFailedUsing(from.label) : voiceHe.locationFailed);
        setVoiceTrip({ phase: "searching", name: place.name, notes: [...notes], others });
      }
      setOriginRaw(from);

      const target = { lat: place.lat, lon: place.lon };
      // A spoken arrival is the driver's decision, so the calculated one is not needed.
      const route = from && !spokenAt
        ? await fetchEta({ lat: from.lat, lon: from.lon }, target, leavesNow ? "now" : routeDeparture)
        : null;
      if (!isCurrent()) return null;
      const searching = route && from
        ? searchWithRoute(trip, route, from)
        : runSearch(
            target, trip.departureAt, trip.arrivalAt, trip.exitAt, trip.parkingKind, from,
            trip.exitTimeFixed, trip.arrivalIsManual, trip.arrivalIsManual, trip,
          );
      // Starting a search resets the sort order, so the spoken one is applied after it. A budget needs prices first.
      if (prefs?.sortBy === "distance") setSortBy("walkDistance");
      else if (prefs?.sortBy === "price" || prefs?.maxPricePerHour) setSortBy("price");
      const found = await searching;
      if (!isCurrent()) return null;
      if (!found) {
        setVoiceTrip(null);
        return voiceHe.searchFailed;
      }
      const order = prefs?.sortBy ? sortNote(found, prefs.sortBy) : null;
      if (order) notes.push(order);
      const missing = missingSources(found).join(". ");
      const count = (found.recommendations?.length ?? 0) + found.unknownPriceAlternatives.length + (found.listings?.length ?? 0);
      setVoiceTrip({
        phase: "done",
        text: missing && count === 0 ? voiceHe.drivingMissing(place.name, missing) : voiceHe.drivingFound(place.name, count),
        notes,
        others,
        results: found,
      });
      return [
        ...notes,
        ...(missing && count === 0
          ? [voiceHe.drivingMissingSpoken(place.name, missing)]
          : [voiceHe.drivingFoundSpoken(place.name, count), ...(missing ? [missing] : [])]),
      ].join(". ");
    } finally {
      if (isCurrent()) endFlow();
    }
  }

  // A tap on another place comes later, and must start from the page as it is then.
  const searchVoiceRef = useRef(searchVoiceDestination);
  searchVoiceRef.current = searchVoiceDestination;

  /** The driver pressed "cancel": no search runs, but the destination stays and its arrival time is still useful. */
  /** Cancels the voice trip and recalculates the route if needed. */
  function cancelVoiceTrip() {
    invalidatePendingSearch();
    if (origin && confirmedDest && !arrivalConfirmed && !routeBusy) {
      void fetchEta({ lat: origin.lat, lon: origin.lon }, confirmedDest, routeDeparture);
    }
  }

  /** Resets the filters and sorting to their defaults and clears the results. */
  function resetFilters() {
    invalidatePendingSearch();
    setSortBy("recommended");
    setShowAllLots(false);
    const resetForm: SearchFormState = {
      ...form,
      radiusM: 800,
      maxWalkingDistanceM: null,
      parkingKind: "both",
    };
    setForm(() => resetForm);
    if (confirmedDest) {
      void runSearch(
        confirmedDest,
        resetForm.departureAt,
        resetForm.arrivalAt,
        resetForm.exitAt,
        resetForm.parkingKind,
        origin,
        resetForm.exitTimeFixed,
        arrivalConfirmed,
        resetForm.arrivalIsManual,
        resetForm,
      );
    }
  }

  /** Changes the parking duration (rounded to 15 minutes, between 15 and 1440) and the exit time. */
  function updatePricingDuration(minutes: number) {
    const nextMinutes = Math.min(1440, Math.max(15, Math.round(minutes / 15) * 15));
    const nextExitAt = form.exitTimeFixed ? form.exitAt : computeExitAt(form.arrivalAt, nextMinutes);
    setForm((current) => ({
      ...current,
      durationMinutes: nextMinutes,
      exitAt: current.exitTimeFixed ? current.exitAt : computeExitAt(current.arrivalAt, nextMinutes),
    }));
    if (confirmedDest && results) {
      void runSearch(
        confirmedDest,
        form.departureAt,
        form.arrivalAt,
        nextExitAt,
        form.parkingKind,
        origin,
        form.exitTimeFixed,
        arrivalConfirmed,
        form.arrivalIsManual,
        { ...form, durationMinutes: nextMinutes, exitAt: nextExitAt },
      );
    }
  }

  // The driver declares they arrive when they leave: apply it and search right away.
  /** Treats the departure time as the arrival and searches at once. */
  function searchWithDepartureAsArrival() {
    if (!confirmedDest || mapPinTarget !== null) {
      setError(he.search.chooseSuggestedDestination);
      return;
    }
    invalidatePendingRoute();
    invalidatePendingSearch();
    const arrivalAt = departNow ? toLocalInput(new Date()) : form.departureAt;
    const exitAt = form.exitTimeFixed ? form.exitAt : computeExitAt(arrivalAt, form.durationMinutes);
    setForm((f) => ({ ...f, departureAt: arrivalAt, arrivalAt, arrivalIsManual: true, exitAt }));
    void runSearch(
      confirmedDest,
      arrivalAt,
      arrivalAt,
      exitAt,
      form.parkingKind,
      origin,
      form.exitTimeFixed,
      true,
      true,
    );
  }

  // One tap on "use my location": the same search again with a real origin and arrival, so that private
  // parking can be searched too. Returns why it could not, or null.
  async function searchWithMyLocation(): Promise<string | null> {
    if (!confirmedDest || mapPinTarget !== null) return he.search.chooseSuggestedDestination;
    const isCurrent = beginFlow();
    try {
      const pos = await getCurrentPosition();
      if (!isCurrent()) return null;
      const from = originFromPosition(pos);
      setOriginRaw(from);
      const route = await fetchEta({ lat: from.lat, lon: from.lon }, confirmedDest, routeDeparture);
      if (!isCurrent()) return null;
      if (!route) return he.search.arrivalFailed;
      await searchWithRoute(latestFormRef.current, route, from);
      return null;
    } catch (err) {
      return isCurrent() ? geoErrorLabel(err) : null;
    } finally {
      if (isCurrent()) endFlow();
    }
  }

  /** Search with the calculated arrival of `route`, which replaces an arrival entered by hand. */
  function searchWithRoute(base: SearchFormState, route: NavigationResult, from: OriginCoords) {
    const next: SearchFormState = {
      ...base,
      departureAt: route.departureAt ?? base.departureAt,
      arrivalAt: route.arrivalAt,
      arrivalIsManual: false,
      exitAt: base.exitTimeFixed ? base.exitAt : computeExitAt(route.arrivalAt, base.durationMinutes),
    };
    setForm(next);
    return runSearch(
      { lat: next.destinationLat!, lon: next.destinationLon! },
      next.departureAt, next.arrivalAt, next.exitAt, next.parkingKind, from,
      next.exitTimeFixed, true, false, next,
    );
  }

  /**
   * Searches public lots (ranked, with route and price) and, when the arrival is confirmed,
   * private listings; stores the results. Validates the times and ignores duplicate requests.
   */
  async function runSearch(
    target: { lat: number; lon: number },
    departureLocal: string,
    arrivalLocal: string,
    exitLocal: string,
    parkingKind: ParkingKind,
    originAtSearch: OriginCoords | null,
    exitTimeFixed: boolean,
    confirmedArrival: boolean,
    manualArrival: boolean = form.arrivalIsManual,
      searchOptions: SearchFormState = form,
  ): Promise<Results | null> {
    if (!arrivalLocal || !exitLocal) {
      setError(he.search.invalidRange);
      return null;
    }
    const arrivalMs = new Date(localInputToUtcIso(arrivalLocal)).getTime();
    const exitMs = new Date(localInputToUtcIso(exitLocal)).getTime();
    if (exitMs <= arrivalMs) {
      setError(he.search.exitTimeBeforeArrival);
      return null;
    }

    const requestKey = JSON.stringify({
      userId: user?.id ?? null,
      target,
      departureLocal,
      arrivalLocal,
      exitLocal,
      parkingKind,
      originAtSearch,
      exitTimeFixed,
      confirmedArrival,
      manualArrival,
      options: searchOptions,
    });
    if (activeSearchKeysRef.current.has(requestKey)) return null;
    activeSearchKeysRef.current.add(requestKey);

    const serial = ++searchSerialRef.current;

    setBusy(true);
    setError(null);
    setSelected(null);
    setResults(null);
    setCompareIds([]);
    setSortBy("recommended");
    setShowAllLots(false);

    const startAt = localInputToUtcIso(arrivalLocal);
    const endAt = localInputToUtcIso(exitLocal);
    const departureAt = localInputToUtcIso(departureLocal);

    const shouldSearchLots = parkingKind === "public" || parkingKind === "both";
    const wantsListings = parkingKind === "private" || parkingKind === "both";
    // Private inventory is bound to a time window, so a placeholder arrival is not searched.
    const arrivalUnconfirmed = wantsListings && !confirmedArrival;
    const shouldSearchListings = wantsListings && confirmedArrival;

    const durationMinutes = Math.ceil((exitMs - arrivalMs) / 60_000);
    const maxTotalAgorot = null;

    const [lotsRes, listingsRes] = await Promise.allSettled([
      shouldSearchLots
        ? lotsApi.searchV2({
            destination: { lat: target.lat, lon: target.lon },
            origin: originAtSearch ?? undefined,
            departure_at: departNow ? undefined : departureAt,
            arrival_at: manualArrival ? startAt : undefined,
            exit_at: exitTimeFixed ? endAt : undefined,
            duration_minutes: exitTimeFixed ? undefined : durationMinutes,
            radius_m: searchOptions.radiusM,
            max_walking_distance_m: searchOptions.maxWalkingDistanceM,
            max_total_agorot: maxTotalAgorot,
            include_unknown_price_alternatives: false,
            parking_kind: parkingKind === "both" ? "public" : parkingKind,
            routing_enabled: originAtSearch !== null || searchOptions.maxWalkingDistanceM !== null,
          })
        : Promise.resolve(null),
      shouldSearchListings
        ? marketplaceApi.searchListings({
            lat: target.lat,
            lon: target.lon,
            radius_m: searchOptions.radiusM,
            vehicle_type: "car" as const,
            start_at: startAt,
            end_at: endAt,
          })
        : Promise.resolve(null as ListingSearchItem[] | null),
    ]);
    activeSearchKeysRef.current.delete(requestKey);

    // Discard stale responses.
    if (!mountedRef.current || searchSerialRef.current !== serial) return null;

    setBusy(false);
    const lotsFailed = shouldSearchLots && lotsRes.status === "rejected";
    const listingsFailed = shouldSearchListings && listingsRes.status === "rejected";
    const requested = shouldSearchLots || shouldSearchListings;
    if (requested && (!shouldSearchLots || lotsFailed) && (!shouldSearchListings || listingsFailed)) {
      const reason =
        lotsRes.status === "rejected"
          ? lotsRes.reason
          : listingsRes.status === "rejected"
            ? listingsRes.reason
            : undefined;
      setError(`${he.search.bothFailed} ${errorMessage(reason)}`);
      setResults(null);
      return null;
    }

    const v2Response = lotsRes.status === "fulfilled" ? lotsRes.value : null;
    const next: Results = {
      recommendations: v2Response?.recommendations ?? null,
      unknownPriceAlternatives: v2Response?.unknown_price_alternatives ?? [],
      v2Degradations: v2Response ? [...v2Response.degradation_messages, ...v2Response.constraint_messages] : [],
      listings: listingsRes.status === "fulfilled" ? listingsRes.value : null,
      startAt,
      endAt,
      durationMinutes,
      fixedExitAt: exitTimeFixed ? endAt : null,
      parkingKind,
      lotsFailed,
      listingsFailed,
      arrivalUnconfirmed,
    };
    setResults(next);
    return next;
  }

  const markers: MapMarker[] = [
    ...[...(results?.recommendations ?? []), ...(results?.unknownPriceAlternatives ?? [])].map((r) => ({
      id: `lot:${r.lot_id}`,
      lat: r.lat,
      lon: r.lon,
      price: formatParkingPrice(r),
      kind: r.arrival_prediction?.validated_for_production
        ? r.arrival_prediction.predicted_status
        : (r.current_occupancy ?? r.availability).tier,
      label: (
        <div>
          <strong>{r.name}</strong>
          <p><strong>{he.lot.futureAvailability}</strong>: {r.arrival_prediction?.validated_for_production
            || r.arrival_prediction?.serving_mode === "experimental"
            ? forecastLabel(r.arrival_prediction.availability_probability)
            : he.lot.predictionUnavailable}</p>
          <p><strong>{he.lot.currentOccupancy}</strong>: {currentOccupancyLabel(
            (r.current_occupancy ?? r.availability).tier,
            (r.current_occupancy ?? r.availability).source,
            (r.current_occupancy ?? r.availability).is_stale,
          )}</p>
          <p><strong>{he.lot.totalCost}</strong>: {formatParkingPrice(r)}</p>
        </div>
      ),
    })),
    ...(results?.listings ?? []).map((l) => ({
      id: `listing:${l.id}`,
      lat: l.lat,
      lon: l.lon,
      kind: "PRIVATE" as const,
      label: <div className="private-map-popover"><ListingCover image={l.images.find((image) => image.is_cover) ?? l.images[0]} metadata={l.listing_metadata} fallbackUrl={l.listing_metadata?.gallery_image_urls?.[0] ?? l.listing_metadata?.image_url} title={l.listing_metadata?.title ?? he.listing.title}/><strong>{l.listing_metadata?.title ?? he.listing.title}</strong>{l.listing_metadata?.approved_demo_media?.ai_generated && <small className="demo-ai-label">תמונת הדגמה שנוצרה בבינה מלאכותית</small>}<p>{l.listing_metadata?.area}</p><p>₪{Number(l.total).toFixed(2)}</p></div>,
    })),
  ];
  const walkingRoutes: MapPolyline[] = (results?.recommendations ?? [])
    .filter((lot) => lot.lot_id === walkingRouteId && (lot.walking.geometry?.length ?? 0) > 1)
    .map((lot) => ({
      id: `walking:${lot.lot_id}`,
      positions: lot.walking.geometry!.map(({ lat, lon }) => [lat, lon] as [number, number]),
    }));

  const voiceSearching = voiceTrip?.phase === "searching";
  // A finished trip describes one set of results and disappears with it.
  const shownTrip = voiceTrip?.phase === "done" && voiceTrip.results !== results ? null : voiceTrip;
  const searching = busy || voiceSearching;

  return (
    <div className="search-layout">
      <div className="stack">
        <form className="card stack search-form" onSubmit={onSubmit}>
          <h1>{he.search.title}</h1>
          {/* Origin */}
          <OriginSelector
            value={origin}
            onChange={(o) => {
              setOrigin(o);
              if (mapPinTarget === "origin") cancelMapSelection();
            }}
            onChooseMap={() => startMapSelection("origin")}
            mapPicking={mapPinTarget === "origin"}
            savedLocations={savedLocations}
          />
          {/* Destination */}
          <div className="destination-field">
            <label htmlFor="search-destination">{he.search.destination}</label>
            <AddressInput
              id="search-destination"
              autoResolve
              confirmed={confirmedDest !== null}
              near={origin?.fromGps ? { lat: origin.lat, lon: origin.lon } : undefined}
              value={form.destinationLabel}
              onChange={(label, coords) => {
                setVoiceCancelSignal((n) => n + 1);
                invalidatePendingRoute();
                invalidatePendingSearch();
                setForm((f) => ({
                  ...f,
                  destinationLabel: label,
                  destinationLat: coords?.lat ?? null,
                  destinationLon: coords?.lon ?? null,
                }));
                if (mapPinTarget === "destination") cancelMapSelection();
              }}
              placeholder={he.search.addressPlaceholder}
            />
          </div>
          <div className="destination-tools">
            {/* Stays enabled during a search: a new recording replaces the one that is running. */}
            <VoiceSearchPanel
              autoSearch
              onConfirmDestination={searchVoiceDestination}
              onRecordingStart={() => { if (voiceSearching) invalidatePendingSearch(); }}
              cancelSignal={voiceCancelSignal}
              followUpEnabled={voiceFollowUpEnabled}
              onFollowUp={handleVoiceFollowUp}
              disabled={mapPinTarget === "origin"}
            />
            <div className="dest-tools">
              <button type="button" className="tool-btn" onClick={() => startMapSelection("destination")}>
                {he.search.chooseDestinationOnMap}
              </button>
              <button
                type="button"
                className="tool-btn"
                onClick={swapOriginDest}
                disabled={!confirmedDest}
                aria-label={he.search.swapOriginDest}
                title={he.search.swapOriginDest}
              >
                &#x21C5;
              </button>
            </div>
          </div>
          {shownTrip && (
            <div className={`voice-trip${voiceSearching ? " is-searching" : ""}`}>
              <div role="status">
                <p className="voice-trip-text">
                  {shownTrip.phase === "searching" ? voiceHe.drivingSearching(shownTrip.name) : shownTrip.text}
                </p>
                {shownTrip.notes.map((note) => <p key={note} className="voice-trip-note">{note}</p>)}
              </div>
              <OtherPlaces places={shownTrip.others.places} onPick={shownTrip.others.pick} />
              {voiceSearching && <button type="button" onClick={cancelVoiceTrip}>{he.common.cancel}</button>}
            </div>
          )}
          {routeError && <p className="error" role="status">{routeError}</p>}
          {import.meta.env.DEV && routeDiagnostic && (
            <small data-testid="route-diagnostic">{routeDiagnostic}</small>
          )}
          {/* Departure/Arrival/Exit */}
          <ArrivalTimeField
            departureAt={form.departureAt}
            departNow={departNow}
            onDepartNow={() => {
              invalidatePendingRoute();
              invalidatePendingSearch();
              setDepartNow(true);
              const now = toLocalInput(new Date());
              setForm((f) => withDeparture(f, now));
            }}
            arrivalAt={form.arrivalAt}
            arrivalIsManual={form.arrivalIsManual}
            exitTimeFixed={form.exitTimeFixed}
            exitAt={form.exitAt}
            durationMinutes={form.durationMinutes}
            etaSeconds={eta?.key === currentEtaKey ? eta.durationSeconds : null}
            etaSource={eta?.key === currentEtaKey ? eta.source : undefined}
            navStatus={navStatus}
            // Arrival is recalculated automatically; this is a manual refresh.
            arrivalAction={
              <button type="button" className="secondary calculate-arrival" onClick={() => void calculateArrival()} disabled={routeBusy}>
                {routeBusy ? he.common.loading : he.search.calculateArrival}
              </button>
            }
            onDepartureChange={(v) => {
              setDepartNow(false);
              invalidatePendingRoute();
              invalidatePendingSearch();
              setForm((f) => withDeparture(f, v));
            }}
            onArrivalChange={(v, isManual) => {
              invalidatePendingRoute();
              invalidatePendingSearch();
              setForm((f) => ({
                ...f,
                arrivalAt: isManual ? v : f.departureAt,
                arrivalIsManual: isManual,
                exitAt: f.exitTimeFixed ? f.exitAt : computeExitAt(isManual ? v : f.departureAt, f.durationMinutes),
              }));
            }}
            onExitChange={(v) => {
              invalidatePendingSearch();
              setForm((f) => ({ ...f, exitAt: v }));
            }}
            onDurationChange={(mins) => {
              invalidatePendingSearch();
              setForm((f) => ({
                ...f,
                durationMinutes: mins,
                exitAt: f.exitTimeFixed ? f.exitAt : computeExitAt(f.arrivalAt, mins),
              }));
            }}
            onExitTimeModeChange={(fixed) => {
              invalidatePendingSearch();
              setForm((f) => ({
                ...f,
                exitTimeFixed: fixed,
                exitAt: fixed ? f.exitAt : computeExitAt(f.arrivalAt, f.durationMinutes),
              }));
            }}
          />
          {/* Radius */}
          <div className="radius-field">
            <div className="radius-header">
              <span className="label">{he.search.radius}</span>
              <span className="radius-value" dir="ltr">{form.radiusM} {he.common.meters}</span>
            </div>
            <input
              type="range"
              min="100"
              max="5000"
              step="100"
              value={form.radiusM}
              aria-label={he.search.radius}
              onChange={(e) => {
                invalidatePendingSearch();
                setForm((f) => ({ ...f, radiusM: Number(e.target.value) }));
              }}
            />
          </div>
          <button type="submit" className="search-submit" disabled={searching || !confirmedDest}>
            {searching ? he.search.searching : he.search.submit}
          </button>
          <button type="button" className="secondary search-reset" onClick={resetFilters}>
            {he.search.resetFilters}
          </button>
          {!confirmedDest && !searching && (
            <p className="muted small">{he.search.destinationRequired}</p>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <p className="muted small">{he.search.mapHint}</p>
        </form>
      </div>

      <div className="map-col" role="region" aria-label={he.search.mapRegionLabel}>
        <form className="mobile-driver-search" onSubmit={onSubmit}>
          <button type="button" className="mobile-destination-trigger" onClick={() => {
            document.querySelector<HTMLInputElement>(".search-form input")?.focus();
          }}>
            {form.destinationLabel || he.search.addressPlaceholder}
          </button>
          <div className="mobile-driver-actions">
            <button type="button" className="secondary" onClick={() => startMapSelection("origin")}>מוצא</button>
            <button type="button" disabled={searching || !confirmedDest} onClick={() => document.querySelector<HTMLFormElement>(".search-form")?.requestSubmit()}>{searching ? he.search.searching : "התחל"}</button>
          </div>
          <details className="mobile-filter-sheet">
            <summary>סינון מתקדם</summary>
            <div className="mobile-filter-content">
              <span>רדיוס חיפוש: {form.radiusM} מטר</span>
              <button type="button" className="secondary" onClick={resetFilters}>{he.search.resetFilters}</button>
            </div>
          </details>
        </form>
        {mapPinTarget && (
          <div className="card stack">
            <p role="status">{mapPinTarget === "origin" ? he.search.selectOriginPin : he.search.selectDestinationPin}</p>
            <div className="booking-actions">
              <button type="button" disabled={!pendingPin} onClick={confirmMapSelection}>{he.search.confirmMapLocation}</button>
              <button type="button" className="secondary" onClick={cancelMapSelection}>{he.common.cancel}</button>
            </div>
          </div>
        )}
        <Map
          center={mapCenter}
          markers={markers}
          polylines={walkingRoutes}
          pin={confirmedDest}
          originPin={origin}
          pendingPin={pendingPin}
          selectedId={selected}
          onMarkerClick={setSelected}
          onMapClick={(lat, lon) => {
            if (mapPinTarget) setPendingPin({ lat, lon });
          }}
        />
        <ul className="legend map-legend" aria-label={he.search.legendLabel}>
          {(
            [
              ["AVAILABLE", he.search.legend.available],
              ["LIMITED", he.search.legend.limited],
              ["FULL", he.search.legend.full],
              ["UNKNOWN", he.search.legend.unknown],
              ["CLOSED", he.search.legend.closed],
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
              {results.lotsFailed ? he.search.v2Failed : he.search.partialListings}
            </p>
          )}
          {results.arrivalUnconfirmed && (
            <PrivateParkingCard onUseLocation={searchWithMyLocation} onUseDeparture={searchWithDepartureAsArrival} disabled={busy} />
          )}
          {results.parkingKind !== "private" && results.recommendations !== null && (
            <section>
              <div className="row results-head">
                <h2>{he.search.topLotsHeading}</h2>
                {results.recommendations.length > 1 && (
                  <div className="row results-tools">
                    <label className="inline">
                      {he.search.sortBy}
                      <select
                        value={sortBy}
                        onChange={(e) => setSortBy(e.target.value as LotSortKey)}
                      >
                        <option value="recommended">{he.search.sortRecommended}</option>
                        <option value="availability">{he.search.sortAvailability}</option>
                        <option value="walkDistance">{he.search.sortWalkingDistance}</option>
                        <option value="walking">{he.search.sortWalking}</option>
                        <option value="driving">{he.search.sortDriving}</option>
                        <option value="price">{voiceHe.sortPriceOption}</option>
                      </select>
                    </label>
                    {results.recommendations.length > 3 && (
                      <button type="button" className="link" onClick={() => setShowAllLots((v) => !v)}>
                        {showAllLots ? he.search.showTopLots : he.search.showAllLots}
                      </button>
                    )}
                  </div>
                )}
              </div>
              {results.recommendations.length === 0 && (
                <p className="muted">{he.search.noRecommendations}</p>
              )}
              {voiceBudget !== null && results.recommendations.length > 0 && (() => {
                const b = summarizeBudget(results.recommendations, voiceBudget);
                return (
                  <p className="muted small" role="status">
                    {voiceHe.budgetSummary(b.within, b.total, voiceBudget, b.unknown)}
                  </p>
                );
              })()}
              <div className="cards">
                {sortLots(results.recommendations, sortBy).slice(0, showAllLots ? undefined : 3).map((r, i) => (
                  <RecommendedLotCard
                    key={r.lot_id}
                    lot={r}
                    durationMinutes={results.durationMinutes}
                    onDurationChange={updatePricingDuration}
                    fixedExitAt={results.fixedExitAt}
                    rank={i + 1}
                    selected={selected === `lot:${r.lot_id}`}
                    onSelect={() => setSelected(`lot:${r.lot_id}`)}
                    comparing={compareIds.includes(r.lot_id)}
                    compareDisabled={compareIds.length >= 3}
                    onToggleCompare={() =>
                      setCompareIds((ids) =>
                        ids.includes(r.lot_id)
                          ? ids.filter((id) => id !== r.lot_id)
                          : ids.length < 3 ? [...ids, r.lot_id] : ids,
                      )
                    }
                    walkingDestination={confirmedDest}
                    onShowWalkingRoute={() => {
                      setSelected(`lot:${r.lot_id}`);
                      setWalkingRouteId(r.lot_id);
                    }}
                  />
                ))}
              </div>
              {compareIds.length >= 2 && (
                <LotComparePanel
                  lots={results.recommendations.filter((r) => compareIds.includes(r.lot_id))}
                  onClose={() => setCompareIds([])}
                />
              )}
            </section>
          )}
          {results.unknownPriceAlternatives.length > 0 && (
            <section aria-labelledby="unknown-price-heading">
              <h2 id="unknown-price-heading">{he.search.unknownPricesHeading}</h2>
              <div className="cards">
                {results.unknownPriceAlternatives.map((lot) => (
                  <RecommendedLotCard
                    key={lot.lot_id}
                    lot={lot}
                    durationMinutes={results.durationMinutes}
                    onDurationChange={updatePricingDuration}
                    fixedExitAt={results.fixedExitAt}
                    selected={selected === `lot:${lot.lot_id}`}
                    onSelect={() => setSelected(`lot:${lot.lot_id}`)}
                  />
                ))}
              </div>
            </section>
          )}
          {results.parkingKind !== "public" && results.listings !== null && (
            <section>
              <h2>{he.search.listingsHeading}</h2>
              {import.meta.env.DEV && <a className="btn secondary" href="/demo-listings">כל שמונה חניות ההדגמה</a>}
              {results.listings.length === 0 && <p className="muted">{he.search.noListings}</p>}
              <div className="cards">
                {sortListings(results.listings, sortBy).map((l) => (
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
