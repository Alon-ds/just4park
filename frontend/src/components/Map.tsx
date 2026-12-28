import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "maplibre-gl/dist/maplibre-gl.css";
import maplibregl from "maplibre-gl";
import { useEffect, useMemo, useRef } from "react";
import type { ReactNode } from "react";
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { TEL_AVIV_CENTER } from "../lib/places";
import type { LotStatus } from "../types";
import { he } from "../i18n/he";
import just4parkStyleContract from "../map/just4park-map-style.json";
import appleInspiredStyle from "../map/just4park-apple-inspired.json";

// Isolated map component: the rest of the app only depends on these props,
// so Leaflet/OSM can be swapped for another provider later.

/** What a map pin stands for: a public lot status, or a private listing. */
export type MarkerKind = LotStatus | "PRIVATE";

/** A pin on the map. */
export interface MapMarker {
  id: string;
  lat: number;
  lon: number;
  /** Decides the pin colour. */
  kind: MarkerKind;
  /** Content of the pin's popup and its accessible name. */
  label: ReactNode;
  /** Optional price text for the pin. */
  price?: string;
}

/** A route line drawn on the map. */
export interface MapPolyline {
  id: string;
  /** Points of the line as [lat, lon] pairs. */
  positions: [number, number][];
}

/** Pin colour for each marker kind. */
export const MARKER_COLORS: Record<MarkerKind, string> = {
  AVAILABLE: "#25965D",
  LIMITED: "#E8B53C",
  FULL: "#D94C4C",
  CLOSED: "#4B5563",
  UNKNOWN: "#929AA4",
  PRIVATE: "#2563eb",
};

/** Simulated lots have a "demo-" id on the server, so their pins are labelled as a demo too. */
export const isDemoMarker = (id: string) => id.startsWith("lot:demo-");

/** Optional custom MapLibre style URL; "disabled" falls back to the Leaflet map. */
const MAPLIBRE_STYLE_URL = import.meta.env.VITE_MAPLIBRE_STYLE_URL as string | undefined;
/** Ready-made styles that can be previewed with ?mapStyle=liberty or ?mapStyle=bright. */
const MAP_STYLE_PREVIEWS: Record<string, string> = {
  liberty: "https://tiles.openfreemap.org/styles/liberty",
  bright: "https://tiles.openfreemap.org/styles/bright",
};
/** The preview style requested in the URL, if any. */
const previewStyleKey = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("mapStyle") : null;
/** The MapLibre style in use, or null when MapLibre is disabled. */
const MAPLIBRE_STYLE = MAPLIBRE_STYLE_URL === "disabled"
  ? null
  : MAP_STYLE_PREVIEWS[previewStyleKey ?? ""] ?? appleInspiredStyle;

/** Props of the map. */
interface Props {
  /** Map centre as [lat, lon]; defaults to central Tel Aviv. */
  center?: [number, number];
  /** Parking pins to show. */
  markers?: MapMarker[];
  /** Route lines to show. */
  polylines?: MapPolyline[];
  /** Destination / picked point, drawn as a ring. */
  pin?: { lat: number; lon: number } | null;
  /** The driver's starting point. */
  originPin?: { lat: number; lon: number } | null;
  /** A point being picked, not yet confirmed. */
  pendingPin?: { lat: number; lon: number } | null;
  /** Id of the highlighted marker; the map moves to it. */
  selectedId?: string | null;
  /** Called with the marker id when a pin is clicked. */
  onMarkerClick?: (id: string) => void;
  /** Called with the coordinates when the map itself is clicked. */
  onMapClick?: (lat: number, lon: number) => void;
  /** Map height (number of px or CSS value). */
  height?: number | string;
}

/** Leaflet helper: reports clicks on the map as coordinates. */
function ClickHandler({ onClick }: { onClick: (lat: number, lon: number) => void }) {
  useMapEvents({ click: (e) => onClick(e.latlng.lat, e.latlng.lng) });
  return null;
}

/** Leaflet helper: moves the map to the given centre when it changes. */
function Recenter({ center }: { center: [number, number] }) {
  const map = useMap();
  const [lat, lon] = center;
  useEffect(() => {
    map.setView([lat, lon]);
  }, [map, lat, lon]);
  return null;
}

/** Leaflet helper: zooms to the selected marker (at least zoom 16). */
function FocusSelectedMarker({ selectedId, latitude, longitude }: {
  selectedId?: string | null;
  latitude?: number;
  longitude?: number;
}) {
  const map = useMap();
  useEffect(() => {
    if (!selectedId || latitude === undefined || longitude === undefined) return;
    map.flyTo([latitude, longitude], Math.max(map.getZoom(), 16), { animate: false });
  }, [map, selectedId, latitude, longitude]);
  return null;
}

/** Builds the teardrop pin icon for Leaflet, larger when selected. */
function pinIcon(color: string, selected: boolean): L.DivIcon {
  const size = selected ? 26 : 20;
  return L.divIcon({
    className: "map-pin",
    html: `<span style="display:block;width:${size}px;height:${size}px;border-radius:50% 50% 50% 0;transform:rotate(-45deg);background:${color};border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.5)"></span>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size],
    popupAnchor: [0, -size],
  });
}

/**
 * Default renderer using MapLibre: draws markers, location pins and routes, adds zoom, locate,
 * 3D and recenter controls, and tracks when the map is ready.
 */
function MapLibreRenderer({ center = TEL_AVIV_CENTER, markers = [], polylines = [], pin, originPin, pendingPin, selectedId, onMarkerClick, onMapClick, height = 380 }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markerRefs = useRef<maplibregl.Marker[]>([]);
  const userInteractedRef = useRef(false);
  const initialCenter = center;
  // The map instance is created once, so the click handler must read the latest callback
  // instead of the one captured at mount; otherwise map pin selection never sees pin mode.
  const onMapClickRef = useRef(onMapClick);
  onMapClickRef.current = onMapClick;

  useEffect(() => {
    if (!containerRef.current || !MAPLIBRE_STYLE) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: MAPLIBRE_STYLE as unknown as maplibregl.StyleSpecification,
      center: [initialCenter[1], initialCenter[0]],
      zoom: 14,
      attributionControl: {},
      cooperativeGestures: true,
    });
    const container = containerRef.current;
    container.dataset.mapReady = "loading";
    const markReady = () => {
      container.dataset.mapReady = "ready";
      container.dataset.mapSources = String(map.areTilesLoaded());
    };
    const markError = (event: maplibregl.ErrorEvent) => {
      container.dataset.mapReady = "error";
      container.dataset.mapError = event.error?.message ?? "Map style or tile loading failed";
    };
    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-left");
    map.addControl(new maplibregl.GeolocateControl({ positionOptions: { enableHighAccuracy: true }, trackUserLocation: false }), "top-left");
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "maplibre-control maplibre-3d-toggle";
    toggle.textContent = "3D";
    toggle.title = "מעבר לתצוגת תלת־ממד";
    let is3d = false;
    const toggle3d = () => {
      is3d = !is3d;
      map.easeTo({ pitch: is3d ? 55 : 0, bearing: is3d ? map.getBearing() : 0, duration: 500 });
      toggle.textContent = is3d ? "2D" : "3D";
    };
    toggle.addEventListener("click", toggle3d);
    map.addControl({ onAdd: () => toggle, onRemove: () => toggle.remove() }, "top-left");
    const recenter = document.createElement("button");
    recenter.type = "button";
    recenter.className = "maplibre-control maplibre-recenter";
    recenter.textContent = "⌖";
    recenter.title = "מרכז את המפה";
    recenter.addEventListener("click", () => { userInteractedRef.current = false; map.easeTo({ center: [initialCenter[1], initialCenter[0]], duration: 420 }); });
    map.addControl({ onAdd: () => recenter, onRemove: () => recenter.remove() }, "top-left");
    map.on("dragstart", () => { userInteractedRef.current = true; });
    const applyJust4ParkStyle = () => {
      for (const layer of map.getStyle().layers ?? []) {
        const id = `${layer.id} ${(layer as { "source-layer"?: string })["source-layer"] ?? ""}`.toLowerCase();
        if (layer.type === "symbol" && /poi|point-of-interest|business/.test(id)) map.setLayoutProperty(layer.id, "visibility", "none");
        if (layer.type === "fill" && /building/.test(id)) map.setPaintProperty(layer.id, "fill-color", "#e3ded6");
        if (layer.type === "fill" && /park|green|landuse/.test(id)) map.setPaintProperty(layer.id, "fill-color", "#dce9d8");
        if (layer.type === "fill" && /water|sea|ocean/.test(id)) map.setPaintProperty(layer.id, "fill-color", "#dbeaf2");
        if (layer.type === "line" && /road|street|highway/.test(id)) map.setPaintProperty(layer.id, "line-color", "#ffffff");
      }
      container.dataset.mapStyle = previewStyleKey ? `${previewStyleKey} preview` : just4parkStyleContract.metadata.just4park.direction;
      markReady();
    };
    map.once("load", applyJust4ParkStyle);
    map.on("error", markError);
    map.on("idle", markReady);
    const resizeObserver = new ResizeObserver(() => map.resize());
    resizeObserver.observe(container);
    mapRef.current = map;
    const handleMapClick = (event: maplibregl.MapMouseEvent) =>
      onMapClickRef.current?.(event.lngLat.lat, event.lngLat.lng);
    map.on("click", handleMapClick);
    return () => {
      map.off("click", handleMapClick);
      map.off("error", markError);
      map.off("idle", markReady);
      resizeObserver.disconnect();
      markerRefs.current.forEach((marker) => marker.remove());
      markerRefs.current = [];
      map.remove();
      mapRef.current = null;
    };
  // The map instance is intentionally created once per renderer mount.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (userInteractedRef.current && !selectedId) return;
    map.easeTo({ center: [center[1], center[0]], duration: 420 });
  }, [center, selectedId]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    markerRefs.current.forEach((marker) => marker.remove());
    markerRefs.current = markers.map((marker) => {
      const selected = marker.id === selectedId;
      const node = document.createElement("button");
      node.type = "button";
      node.className = `maplibre-parking-pin ${selected ? "is-selected" : ""}`;
      node.style.setProperty("--marker-color", MARKER_COLORS[marker.kind]);
      node.innerHTML = `<svg viewBox="0 0 32 40" aria-hidden="true" focusable="false"><path d="M16 2C8.3 2 2 8.3 2 16c0 9.7 14 22 14 22s14-12.3 14-22C30 8.3 23.7 2 16 2Z" fill="currentColor" stroke="white" stroke-width="2.5"/><circle cx="16" cy="16" r="4" fill="white"/></svg>`;
      node.setAttribute("aria-label", typeof marker.label === "string" ? marker.label : marker.id);
      if (isDemoMarker(marker.id)) {
        node.title = he.lot.demoPin;
        node.setAttribute("aria-label", he.lot.demoPin);
      }
      node.addEventListener("click", (event) => { event.stopPropagation(); onMarkerClick?.(marker.id); });
      return new maplibregl.Marker({ element: node, anchor: "bottom" }).setLngLat([marker.lon, marker.lat]).addTo(map);
    });
    const pinMarkers = [
      pin && { point: pin, className: "maplibre-location-pin is-destination", label: "יעד" },
      originPin && { point: originPin, className: "maplibre-location-pin is-origin", label: "מוצא" },
      pendingPin && { point: pendingPin, className: "maplibre-location-pin is-pending", label: "מיקום בבחירה" },
    ].filter(Boolean) as { point: { lat: number; lon: number }; className: string; label: string }[];
    const locationMarkers = pinMarkers.map(({ point, className, label }) => {
      const node = document.createElement("span");
      node.className = className;
      node.setAttribute("aria-label", label);
      return new maplibregl.Marker({ element: node, anchor: "center" }).setLngLat([point.lon, point.lat]).addTo(map);
    });
    if (selectedId) {
      const selected = markers.find((marker) => marker.id === selectedId);
      if (selected) map.easeTo({ center: [selected.lon, selected.lat], zoom: Math.max(map.getZoom(), 16), duration: 420 });
    }
    return () => locationMarkers.forEach((marker) => marker.remove());
  }, [markers, pin, originPin, pendingPin, selectedId, onMarkerClick]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const sourceId = "just4park-routes";
    const addRoutes = () => {
      const data: GeoJSON.FeatureCollection<GeoJSON.LineString> = {
        type: "FeatureCollection",
        features: polylines.map((route) => ({ type: "Feature", properties: { id: route.id }, geometry: { type: "LineString", coordinates: route.positions.map(([lat, lon]) => [lon, lat]) } })),
      };
      if (map.getSource(sourceId)) (map.getSource(sourceId) as maplibregl.GeoJSONSource).setData(data);
      else {
        map.addSource(sourceId, { type: "geojson", data });
        map.addLayer({ id: "just4park-route-line", type: "line", source: sourceId, paint: { "line-color": "#007AFF", "line-width": 5, "line-opacity": 0.9, "line-dasharray": [1, 2] } });
      }
    };
    if (map.isStyleLoaded()) addRoutes(); else map.once("load", addRoutes);
    return () => { map.off("load", addRoutes); };
  }, [polylines]);

  return <div ref={containerRef} className="map maplibre-map" style={{ height }} data-map-engine="maplibre" data-route-count={polylines.length} />;
}

/**
 * Map used across the app. The rest of the app only depends on its props, so the engine can
 * change: MapLibre by default, or Leaflet with OpenStreetMap tiles when MapLibre is disabled.
 */
export function Map({
  center = TEL_AVIV_CENTER,
  markers = [],
  polylines = [],
  pin,
  originPin,
  pendingPin,
  selectedId,
  onMarkerClick,
  onMapClick,
  height = 380,
}: Props) {
  const icons = useMemo(() => {
    const out = {} as Record<string, L.DivIcon>;
    for (const kind of Object.keys(MARKER_COLORS) as MarkerKind[]) {
      out[kind] = pinIcon(MARKER_COLORS[kind], false);
      out[`${kind}:sel`] = pinIcon(MARKER_COLORS[kind], true);
    }
    return out;
  }, []);
  if (MAPLIBRE_STYLE) {
    return <MapLibreRenderer center={center} markers={markers} polylines={polylines} pin={pin} originPin={originPin} pendingPin={pendingPin} selectedId={selectedId} onMarkerClick={onMarkerClick} onMapClick={onMapClick} height={height} />;
  }
  return (
    <MapContainer center={center} zoom={15} style={{ height }} className="map" scrollWheelZoom>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Recenter center={center} />
      <FocusSelectedMarker
        selectedId={selectedId}
        latitude={markers.find((marker) => marker.id === selectedId)?.lat}
        longitude={markers.find((marker) => marker.id === selectedId)?.lon}
      />
      {onMapClick && <ClickHandler onClick={onMapClick} />}
      {pin && (
        <CircleMarker
          center={[pin.lat, pin.lon]}
          radius={9}
          pathOptions={{ color: "#111827", weight: 3, fillColor: "#fff", fillOpacity: 0.6 }}
        />
      )}
      {originPin && (
        <CircleMarker
          center={[originPin.lat, originPin.lon]}
          radius={8}
          pathOptions={{ color: "#1d4ed8", weight: 3, fillOpacity: 0.65 }}
        />
      )}
      {pendingPin && (
        <CircleMarker
          center={[pendingPin.lat, pendingPin.lon]}
          radius={12}
          pathOptions={{ color: "#2563eb", weight: 3, dashArray: "4 4", fillOpacity: 0.15 }}
        />
      )}
      {polylines.map((route) => (
        <Polyline key={route.id} positions={route.positions} pathOptions={{ color: "#007AFF", weight: 5, dashArray: "6 8", className: "walking-route-path" }} />
      ))}
      {markers.map((m) => (
        <Marker
          key={m.id}
          position={[m.lat, m.lon]}
          icon={icons[m.id === selectedId ? `${m.kind}:sel` : m.kind]}
          eventHandlers={{ click: () => onMarkerClick?.(m.id) }}
        >
          <Popup><div>{isDemoMarker(m.id) && <small>{he.lot.demoTag}</small>}{m.label}</div></Popup>
        </Marker>
      ))}
    </MapContainer>
  );
}
