import { useEffect, useRef, useState } from "react";
import { he } from "../i18n/he";
import { AddressInput } from "./AddressInput";
import { getCurrentPosition, isGeoError } from "../lib/geolocation";
import type { GeoResult } from "../lib/geolocation";
import type { SavedLocation } from "../types";

export interface OriginCoords {
  lat: number;
  lon: number;
  label: string;
  /** true = acquired from device GPS */
  fromGps?: boolean;
  accuracyM?: number;
}

interface Props {
  value: OriginCoords | null;
  onChange: (origin: OriginCoords | null) => void;
  onChooseMap: () => void;
  mapPicking: boolean;
  /** Server-fetched saved locations passed down from the page. */
  savedLocations?: SavedLocation[];
}

type Mode = "idle" | "locating" | "manual";

function geoErrorLabel(kind: string): string {
  if (kind === "permission_denied") return he.origin.permissionDenied;
  if (kind === "timeout") return he.origin.timeout;
  if (kind === "insecure_context") return he.origin.insecure;
  return he.origin.unavailable;
}

export function OriginSelector({ value, onChange, onChooseMap, mapPicking, savedLocations = [] }: Props) {
  const [mode, setMode] = useState<Mode>("idle");
  const [manualText, setManualText] = useState("");
  const [geoError, setGeoError] = useState<string | null>(null);
  const gpsRequest = useRef(0);
  useEffect(() => () => { gpsRequest.current += 1; }, []);
  const knownLocations = savedLocations.filter((l) => l.slot === "home" || l.slot === "work");

  async function requestGps() {
    if (mapPicking) return;
    const request = ++gpsRequest.current;
    setMode("locating");
    setGeoError(null);
    try {
      const pos: GeoResult = await getCurrentPosition();
      if (request !== gpsRequest.current) return;
      onChange({
        lat: pos.lat,
        lon: pos.lon,
        label: he.origin.locatedAt(pos.accuracyM),
        fromGps: true,
        accuracyM: pos.accuracyM,
      });
      setMode("idle");
    } catch (err) {
      if (request !== gpsRequest.current) return;
      const kind = isGeoError(err) ? err.kind : "position_unavailable";
      setGeoError(geoErrorLabel(kind));
      setMode("manual");
    }
  }

  function chooseMap() {
    gpsRequest.current += 1;
    setMode("idle");
    setGeoError(null);
    onChooseMap();
  }

  function selectSavedLocation(id: string) {
    const loc = savedLocations.find((l) => l.id === id);
    if (!loc) return;
    gpsRequest.current += 1;
    onChange({ lat: loc.lat, lon: loc.lon, label: `${loc.name} (${he.origin.notGps})` });
    setMode("idle");
    setGeoError(null);
  }

  function clear() {
    gpsRequest.current += 1;
    onChange(null);
    setManualText("");
    setGeoError(null);
    setMode("idle");
  }

  const displayLabel = value?.label ?? "";

  return (
    <div className="origin-selector">
      <span className="label">{he.origin.label}</span>
      {value && (
        <div className="origin-value">
          <span className="origin-label">{displayLabel}</span>
          <button type="button" className="link small" onClick={clear} aria-label={he.origin.clear}>
            {he.origin.clear}
          </button>
        </div>
      )}
      {!value && (
        <div className="origin-actions">
          <button
            type="button"
            className="secondary"
            onClick={requestGps}
            disabled={mapPicking || mode === "locating"}
            aria-busy={mode === "locating"}
          >
            {mode === "locating" ? he.origin.locating : he.origin.currentLocation}
          </button>
          {knownLocations.map((loc) => (
            <button
              key={loc.id}
              type="button"
              className="secondary"
              disabled={mapPicking}
              onClick={() => selectSavedLocation(loc.id)}
              title={loc.address}
            >
              {loc.name}
            </button>
          ))}
          <button type="button" className="secondary" onClick={chooseMap} disabled={mapPicking}>
            {he.origin.mapPin}
          </button>
          <button
            type="button"
            className="secondary"
            disabled={mapPicking}
            onClick={() => {
              gpsRequest.current += 1;
              setGeoError(null);
              setMode(mode === "manual" ? "idle" : "manual");
            }}
          >
            {he.origin.manual}
          </button>
        </div>
      )}
      {geoError && (
        <p className="error-inline" role="alert">
          {geoError}
        </p>
      )}
      {mode === "manual" && !value && !mapPicking && (
        <AddressInput
          value={manualText}
          ariaLabel={he.origin.label}
          autoFocus
          onChange={(label, coords) => {
            setManualText(label);
            if (coords) {
              gpsRequest.current += 1;
              onChange({ ...coords, label });
              setMode("idle");
              setGeoError(null);
            }
          }}
        />
      )}
    </div>
  );
}
