import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { errorMessage } from "../api/client";
import { lotsApi, marketplaceApi, routinesApi, savedLocationsApi } from "../api/services";
import type { RecommendedLot } from "../api/services";
import { AddressInput } from "../components/AddressInput";
import { ArrivalTimeField } from "../components/ArrivalTimeField";
import { ListingCard } from "../components/ListingCard";
import { ListingCover } from "../components/ListingCover";
import { Map, MARKER_COLORS } from "../components/Map";
import type { MapMarker, MapPolyline } from "../components/Map";
import { OriginSelector } from "../components/OriginSelector";
import type { OriginCoords } from "../components/OriginSelector";
import { LotComparePanel } from "../components/LotComparePanel";
import { RecommendedLotCard } from "../components/RecommendedLotCard";
import { useAuth } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import { forecastLabel } from "../lib/forecastLabel";
import { currentOccupancyLabel } from "../lib/currentOccupancy";
import { getCurrentPositionWithRetry, isGeoError } from "../lib/geolocation";
import { shekelsToAgorot } from "../lib/money";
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
import { todaySuggestion } from "../lib/suggestion";
import { localInputToUtcIso, toLocalInput } from "../lib/time";
import type { ListingSearchItem, ParkingKind, Routine, SavedLocation, SearchFormState } from "../types";

interface Results {
  recommendations: RecommendedLot[] | null;
  unknownPriceAlternatives: RecommendedLot[];
  v2Degradations: string[];
  listings: ListingSearchItem[] | null;
  startAt: string;
  endAt: string;
  durationMinutes: number;
  fixedExitAt: string | null;
  parkingKind: ParkingKind;
  lotsFailed: boolean;
  listingsFailed: boolean;
  /** Private parking was requested but not searched: the arrival time is unconfirmed. */
  arrivalUnconfirmed: boolean;
}

const DEFAULT_DURATION_MINUTES = 120;

function computeExitAt(arrivalAt: string, durationMinutes: number): string {
  if (!arrivalAt) return "";
  const ms = new Date(localInputToUtcIso(arrivalAt)).getTime() + durationMinutes * 60_000;
  return toLocalInput(new Date(ms));
}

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
    maxPrice: "",
    includeUnknownPriceAlternatives: false,
    parkingKind: "both",
  };
}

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

type MapPinTarget = "origin" | "destination";
type LotSortKey = "recommended" | "availability" | "price" | "walkDistance" | "walking" | "driving";

function sortLots(lots: RecommendedLot[], key: LotSortKey): RecommendedLot[] {
  if (key === "recommended") return lots;
  const sorted = lots.map((lot, index) => ({ lot, index }));
  sorted.sort(({ lot: a, index: ai }, { lot: b, index: bi }) => {
    if (key === "availability") {
      const tier = (lot: RecommendedLot): number => {
        const p = lot.arrival_prediction?.validated_for_production
          ? lot.arrival_prediction.availability_probability : null;
        if (p !== null && p !== undefined && Number.isFinite(p)) return p > 0.5 ? 0 : p < 0.5 ? 5 : 3;
        const current = lot.current_occupancy ?? lot.availability;
        const freshLive = current.source === "live"
          && !current.is_stale
          && current.confidence > 0
          && current.freshness_minutes !== null
          && Number.isFinite(current.freshness_minutes)
          && current.freshness_minutes >= 0
          && current.freshness_minutes <= 10;
        if (freshLive && current.tier === "AVAILABLE") return 1;
        if (freshLive && current.tier === "LIMITED") return 2;
        if (freshLive && current.tier === "FULL") return 6;
        if (current.tier === "CLOSED") return 7;
        return 4;
      };
      const tierDifference = tier(a) - tier(b);
      if (tierDifference !== 0) return tierDifference;
      const ap = a.arrival_prediction?.validated_for_production ? a.arrival_prediction.availability_probability ?? -1 : -1;
      const bp = b.arrival_prediction?.validated_for_production ? b.arrival_prediction.availability_probability ?? -1 : -1;
      return bp - ap;
    }
    if (key === "price") {
      const ap = a.price.total_agorot ?? Infinity;
      const bp = b.price.total_agorot ?? Infinity;
      return ap - bp;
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

export function SearchPage() {
  const { user } = useAuth();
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
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [savedLocations, setSavedLocations] = useState<SavedLocation[]>([]);
  const [savedLocationsReady, setSavedLocationsReady] = useState(false);
  const [favoritePendingId, setFavoritePendingId] = useState<string | null>(null);
  const [favoriteError, setFavoriteError] = useState<string | null>(null);
  const [dismissedSuggestionId, setDismissedSuggestionId] = useState<string | null>(null);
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
  const [eta, setEta] = useState<NavigationResult | null>(null);
  const [navStatus, setNavStatus] = useState<NavigationStatus>("idle");
  const mountedRef = useRef(true);
  const latestFormRef = useRef(form);
  latestFormRef.current = form;

  useEffect(() => {
    mountedRef.current = true;
    const searchSerial = searchSerialRef;
    const etaSerial = etaSerialRef;
    const gpsSerial = gpsSerialRef;
    const activeEtaKey = activeEtaKeyRef;
    return () => {
      mountedRef.current = false;
      searchSerial.current++;
      etaSerial.current++;
      gpsSerial.current++;
      if (activeEtaKey.current) abortInflight(activeEtaKey.current);
    };
  }, []);

  function invalidatePendingSearch() {
    searchSerialRef.current++;
    setBusy(false);
    setResults(null);
    setSelected(null);
    setWalkingRouteId(null);
    setCompareIds([]);
    setError(null);
  }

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
    let cancelled = false;
    routinesApi
      .list()
      .then((r) => !cancelled && setRoutines(r))
      .catch(() => {});
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    setSavedLocationsReady(false);
    setSavedLocations([]);
    if (!user) return;
    let cancelled = false;
    savedLocationsApi
      .list()
      .then((r) => {
        if (!cancelled) {
          setSavedLocations(r);
          setSavedLocationsReady(true);
        }
      })
      .catch(() => {
        if (!cancelled) setSavedLocationsReady(false);
      });
    return () => { cancelled = true; };
  }, [user]);

  async function toggleFavoriteLot(lot: RecommendedLot) {
    if (!user || favoritePendingId) return;
    const existing = savedLocations.find((location) =>
      location.slot === null
      && location.name === lot.name
      && location.lat === lot.lat
      && location.lon === lot.lon,
    );
    setFavoritePendingId(lot.lot_id);
    setFavoriteError(null);
    try {
      if (existing) {
        await savedLocationsApi.remove(existing.id);
        setSavedLocations((locations) => locations.filter((location) => location.id !== existing.id));
      } else {
        const saved = await savedLocationsApi.create({
          slot: null,
          name: lot.name,
          address: lot.address ?? "",
          lat: lot.lat,
          lon: lot.lon,
        });
        setSavedLocations((locations) => [...locations, saved]);
      }
    } catch {
      setFavoriteError("לא ניתן לעדכן את רשימת המועדפים. נסו שוב.");
    } finally {
      setFavoritePendingId(null);
    }
  }

  // Use server-side enabled flag; filter disabled routines
  const suggestion = useMemo(() => {
    const enabled = routines.filter((r) => r.enabled);
    const s = todaySuggestion(enabled);
    if (!s || s.routine.id === dismissedSuggestionId) return null;
    return s;
  }, [routines, dismissedSuggestionId]);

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

  function startMapSelection(target: MapPinTarget) {
    setMapPinTarget(target);
    setPendingPin(null);
  }

  function cancelMapSelection() {
    setMapPinTarget(null);
    setPendingPin(null);
  }

  function confirmMapSelection() {
    if (!pendingPin || !mapPinTarget) return;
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

  async function fetchEta(
    loc: { lat: number; lon: number },
    dest: { lat: number; lon: number },
    departureLocal: string,
  ) {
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
        if (isStale()) return;
        applyEtaResult(nav);
      } catch (err) {
        if (isStale()) return;
        handleEtaError(err);
      } finally {
        if (etaSerialRef.current === serial && activeEtaKeyRef.current === key) {
          activeEtaKeyRef.current = null;
        }
        if (etaSerialRef.current === serial) setRouteBusy(false);
      }
      return;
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
      if (isStale()) return;
      applyEtaResult(nav);
    } catch (err) {
      if (isStale()) return;
      handleEtaError(err);
    } finally {
      removeInflight(key, entry);
      if (etaSerialRef.current === serial && activeEtaKeyRef.current === key) {
        activeEtaKeyRef.current = null;
      }
      if (etaSerialRef.current === serial) setRouteBusy(false);
    }
  }

  function applyEtaResult(nav: NavigationResult) {
    const latestForm = latestFormRef.current;
    if (!latestForm.arrivalIsManual &&
        (latestForm.arrivalAt !== nav.arrivalAt || !arrivalConfirmedRef.current)) {
      invalidatePendingSearch();
    }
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

  function handleEtaError(err: unknown) {
    const errorStatus = classifyNavigationError(err);
    setNavStatus(errorStatus);
    setEta(null);
    setForm(resetAutoArrival);
    setRouteError(navigationStatusMessage(errorStatus));
    setRouteDiagnostic(getNavigationDiagnostic(err));
  }

  async function calculateArrival() {
    if (routeBusy) return;
    if (form.destinationLabel.trim() && confirmedDest === null) {
      setRouteError(he.search.chooseSuggestedDestination);
      return;
    }
    // Use existing origin coords (from GPS, map pin, or saved location) if available
    const loc = origin ? { lat: origin.lat, lon: origin.lon } : null;
    if (loc && confirmedDest) {
      return fetchEta(loc, confirmedDest, routeDeparture);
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
      invalidatePendingSearch();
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
    // Skip if we already have a valid result for these exact inputs
    if (arrivalConfirmedRef.current) return;
    const timer = setTimeout(() => {
      if (!arrivalConfirmedRef.current) void fetchEta(origin, confirmedDest, routeDeparture);
    }, 500);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentEtaKey, form.arrivalIsManual]);

  function swapOriginDest() {
    if (!confirmedDest) return;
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

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!confirmedDest || mapPinTarget !== null) {
      setError(he.search.chooseSuggestedDestination);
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

  function resetFilters() {
    invalidatePendingSearch();
    setSortBy("recommended");
    setShowAllLots(false);
    const resetForm: SearchFormState = {
      ...form,
      radiusM: 800,
      maxWalkingDistanceM: null,
      maxPrice: "",
      includeUnknownPriceAlternatives: false,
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

  // The driver declares they arrive when they leave: apply it and search right away.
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

  // Populate origin + destination from suggestion; preserve parking duration
  function applySuggestion() {
    if (!suggestion || busy) return;
    invalidatePendingRoute();
    invalidatePendingSearch();
    const suggDest = { lat: suggestion.routine.destination_lat, lon: suggestion.routine.destination_lon };
    cancelMapSelection();

    // Use routine's duration_minutes if present; otherwise keep the current form duration
    let durationMs: number;
    if (suggestion.routine.duration_minutes) {
      durationMs = suggestion.routine.duration_minutes * 60_000;
    } else {
      const currentArrivalMs = new Date(localInputToUtcIso(form.arrivalAt)).getTime();
      const currentExitMs = new Date(localInputToUtcIso(form.exitAt)).getTime();
      durationMs = Math.max(currentExitMs - currentArrivalMs, 60 * 60_000);
    }

    setDepartNow(false); // An explicitly chosen routine is a scheduled trip.
    const departureWhen = suggestion.when;
    const arrivalWhen = departureWhen; // placeholder until ETA is resolved
    const exitAt = toLocalInput(new Date(new Date(localInputToUtcIso(arrivalWhen)).getTime() + durationMs));

    if (suggestion.routine.origin_lat !== null && suggestion.routine.origin_lon !== null) {
      setOrigin({
        lat: suggestion.routine.origin_lat,
        lon: suggestion.routine.origin_lon,
        label: suggestion.routine.label || he.origin.notGps,
      });
    }

    const durationMins = suggestion.routine.duration_minutes ?? Math.round(durationMs / 60_000);
    setForm((f) => ({
      ...f,
      destinationLabel: suggestion.destinationName,
      destinationLat: suggDest.lat,
      destinationLon: suggDest.lon,
      departureAt: departureWhen,
      arrivalAt: arrivalWhen,
      arrivalIsManual: false,
      exitTimeFixed: false,
      durationMinutes: durationMins,
      exitAt,
      ...(suggestion.routine.radius_m ? { radiusM: suggestion.routine.radius_m } : {}),
      ...(suggestion.routine.parking_kind ? { parkingKind: suggestion.routine.parking_kind as ParkingKind } : {}),
      // Fix: use != null to preserve explicit zero budget (truthy check would drop 0)
      ...(suggestion.routine.max_budget_agorot != null
        ? { maxPrice: (suggestion.routine.max_budget_agorot / 100).toFixed(2) }
        : {}),
    }));
  }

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
    if (activeSearchKeysRef.current.has(requestKey)) return;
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
    const maxTotalAgorot = shekelsToAgorot(searchOptions.maxPrice);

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
            include_unknown_price_alternatives: maxTotalAgorot !== null && searchOptions.includeUnknownPriceAlternatives,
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
            ...(searchOptions.maxPrice !== "" ? { max_price: Number(searchOptions.maxPrice) } : {}),
          })
        : Promise.resolve(null as ListingSearchItem[] | null),
    ]);
    activeSearchKeysRef.current.delete(requestKey);

    // Discard stale responses.
    if (!mountedRef.current || searchSerialRef.current !== serial) return;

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
      return;
    }

    const v2Response = lotsRes.status === "fulfilled" ? lotsRes.value : null;
    setResults({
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
    });
  }

  const markers: MapMarker[] = [
    ...[...(results?.recommendations ?? []), ...(results?.unknownPriceAlternatives ?? [])].map((r) => ({
      id: `lot:${r.lot_id}`,
      lat: r.lat,
      lon: r.lon,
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
          {r.arrival_prediction?.serving_mode === "experimental" && (
            <p>{he.lot.experimentalPreview}</p>
          )}
          <p><strong>{he.lot.currentOccupancy}</strong>: {currentOccupancyLabel(
            (r.current_occupancy ?? r.availability).tier,
            (r.current_occupancy ?? r.availability).source,
          )}</p>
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

  return (
    <div className="search-layout">
      <div className="stack">
        {suggestion && (
          <div className="card suggestion" data-testid="suggestion">
            <p>{he.search.suggestion.leavingToday(suggestion.time, suggestion.destinationName)}</p>
            <div className="booking-actions">
              <button type="button" onClick={applySuggestion} disabled={busy}>
                {he.search.suggestion.action}
              </button>
              <button
                type="button"
                className="link small"
                onClick={() => setDismissedSuggestionId(suggestion.routine.id)}
                aria-label={he.search.suggestion.dismiss}
              >
                {he.search.suggestion.dismiss}
              </button>
            </div>
          </div>
        )}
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
          <label>
            {he.search.destination}
            <AddressInput
              value={form.destinationLabel}
              onChange={(label, coords) => {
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
          </label>
          <div className="row">
            <button type="button" className="secondary" onClick={() => startMapSelection("destination")}>
              {he.search.chooseDestinationOnMap}
            </button>
            <button
              type="button"
              className="secondary"
              onClick={swapOriginDest}
              disabled={!confirmedDest}
              aria-label={he.search.swapOriginDest}
              title={he.search.swapOriginDest}
            >
              &#x21C5;
            </button>
          </div>
          {/* ETA calculation */}
          <div className="row">
            <button type="button" className="secondary" onClick={() => void calculateArrival()} disabled={routeBusy}>
              {routeBusy ? he.common.loading : he.search.calculateArrival}
            </button>
          </div>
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
              setForm((f) => ({ ...f, departureAt: now, arrivalAt: f.arrivalIsManual ? f.arrivalAt : now,
                exitAt: f.exitTimeFixed ? f.exitAt : computeExitAt(f.arrivalIsManual ? f.arrivalAt : now, f.durationMinutes) }));
            }}
            arrivalAt={form.arrivalAt}
            arrivalIsManual={form.arrivalIsManual}
            exitTimeFixed={form.exitTimeFixed}
            exitAt={form.exitAt}
            durationMinutes={form.durationMinutes}
            etaSeconds={eta?.key === currentEtaKey ? eta.durationSeconds : null}
            etaSource={eta?.key === currentEtaKey ? eta.source : undefined}
            navStatus={navStatus}
            onDepartureChange={(v) => {
              setDepartNow(false);
              invalidatePendingRoute();
              invalidatePendingSearch();
              setForm((f) => ({
                ...f,
                departureAt: v,
                arrivalAt: f.arrivalIsManual ? f.arrivalAt : v,
                exitAt: f.exitTimeFixed ? f.exitAt : computeExitAt(f.arrivalIsManual ? f.arrivalAt : v, f.durationMinutes),
              }));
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
          {/* Parking type */}
          <fieldset>
            <legend>{he.search.parkingKind}</legend>
            {(["public", "private", "both"] as ParkingKind[]).map((kind) => (
              <label key={kind} className="inline">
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
          {/* Budget */}
          <label>
            {he.search.maxWalkingDistance}
            <select
              value={form.maxWalkingDistanceM ?? ""}
              onChange={(e) => {
                invalidatePendingSearch();
                setForm((f) => ({ ...f, maxWalkingDistanceM: e.target.value ? Number(e.target.value) : null }));
              }}
            >
              <option value="">{he.search.noLimit}</option>
              {[250, 500, 800, 1200, 2000].map((meters) => (
                <option key={meters} value={meters}>{meters} {he.common.meters}</option>
              ))}
            </select>
          </label>
          <label>
            {he.search.maxPrice}
            <input
              type="number"
              min="0"
              step="0.01"
              value={form.maxPrice}
              placeholder={he.search.noLimit}
              onChange={(e) => {
                invalidatePendingSearch();
                setForm((f) => ({ ...f, maxPrice: e.target.value }));
              }}
            />
          </label>
          {form.parkingKind !== "private" && shekelsToAgorot(form.maxPrice) !== null && (
            <label className="inline">
              <input
                type="checkbox"
                checked={form.includeUnknownPriceAlternatives}
                onChange={(e) => {
                  invalidatePendingSearch();
                  setForm((f) => ({ ...f, includeUnknownPriceAlternatives: e.target.checked }));
                }}
              />
              {he.search.showUnknownPrices}
            </label>
          )}
          <button type="submit" disabled={busy || !confirmedDest}>
            {busy ? he.search.searching : he.search.submit}
          </button>
          <button type="button" className="secondary" onClick={resetFilters}>
            {he.search.resetFilters}
          </button>
          {!confirmedDest && !busy && (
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
        <ul className="legend" aria-label={he.search.mapRegionLabel}>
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
          {favoriteError && <p className="error" role="alert">{favoriteError}</p>}
          {(results.lotsFailed || results.listingsFailed) && (
            <p className="warning" role="alert">
              {results.lotsFailed ? he.search.v2Failed : he.search.partialListings}
            </p>
          )}
          {results.v2Degradations.length > 0 && (
            <ul className="degradations muted small" aria-label={he.search.searchNotes}>
              {results.v2Degradations.map((msg, i) => (
                <li key={i}>{msg}</li>
              ))}
            </ul>
          )}
          {results.parkingKind !== "private" && results.recommendations !== null && (
            <section>
              <div className="row" style={{ justifyContent: "space-between", alignItems: "center" }}>
                <h2>{he.search.topLotsHeading}</h2>
                {results.recommendations.length > 1 && (
                  <div className="row" style={{ gap: ".4rem" }}>
                    <label className="inline small">
                      {he.search.sortBy}
                      <select
                        value={sortBy}
                        onChange={(e) => setSortBy(e.target.value as LotSortKey)}
                        style={{ minHeight: "36px", fontSize: "var(--text-label)" }}
                      >
                        <option value="recommended">{he.search.sortRecommended}</option>
                        <option value="availability">{he.search.sortAvailability}</option>
                        <option value="price">{he.search.sortPrice}</option>
                        <option value="walkDistance">{he.search.sortWalkingDistance}</option>
                        <option value="walking">{he.search.sortWalking}</option>
                        <option value="driving">{he.search.sortDriving}</option>
                      </select>
                    </label>
                    {results.recommendations.length > 3 && (
                      <button type="button" className="link small" onClick={() => setShowAllLots((v) => !v)}>
                        {showAllLots ? he.search.showTopLots : he.search.showAllLots}
                      </button>
                    )}
                  </div>
                )}
              </div>
              {results.recommendations.length === 0 && (
                <p className="muted">{he.search.noRecommendations}</p>
              )}
              <div className="cards">
                {sortLots(results.recommendations, sortBy).slice(0, showAllLots ? undefined : 3).map((r, i) => (
                  <RecommendedLotCard
                    key={r.lot_id}
                    lot={r}
                    durationMinutes={results.durationMinutes}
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
                    favorite={savedLocations.some((location) => location.slot === null && location.name === r.name && location.lat === r.lat && location.lon === r.lon)}
                    favoriteBusy={favoritePendingId === r.lot_id}
                    favoriteDisabled={favoritePendingId !== null}
                    onToggleFavorite={user && savedLocationsReady ? () => void toggleFavoriteLot(r) : undefined}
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
                    fixedExitAt={results.fixedExitAt}
                    selected={selected === `lot:${lot.lot_id}`}
                    onSelect={() => setSelected(`lot:${lot.lot_id}`)}
                    favorite={savedLocations.some((location) => location.slot === null && location.name === lot.name && location.lat === lot.lat && location.lon === lot.lon)}
                    favoriteBusy={favoritePendingId === lot.lot_id}
                    favoriteDisabled={favoritePendingId !== null}
                    onToggleFavorite={user && savedLocationsReady ? () => void toggleFavoriteLot(lot) : undefined}
                  />
                ))}
              </div>
            </section>
          )}
          {results.arrivalUnconfirmed && (
            <div className="card stack" role="status">
              <p>{he.search.arrivalUnconfirmed}</p>
              <button
                type="button"
                className="secondary"
                disabled={busy}
                onClick={searchWithDepartureAsArrival}
              >
                {he.search.useDepartureAsArrival}
              </button>
            </div>
          )}
          {results.parkingKind !== "public" && results.listings !== null && (
            <section>
              <h2>{he.search.listingsHeading}</h2>
              {import.meta.env.DEV && <a className="btn secondary" href="/demo-listings">כל שמונה חניות ההדגמה</a>}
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
