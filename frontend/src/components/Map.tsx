import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useMemo } from "react";
import type { ReactNode } from "react";
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { TEL_AVIV_CENTER } from "../lib/places";
import type { LotStatus } from "../types";

// Isolated map component: the rest of the app only depends on these props,
// so Leaflet/OSM can be swapped for another provider later.

export type MarkerKind = LotStatus | "PRIVATE";

export interface MapMarker {
  id: string;
  lat: number;
  lon: number;
  kind: MarkerKind;
  label: ReactNode;
}

export interface MapPolyline {
  id: string;
  positions: [number, number][];
}

export const MARKER_COLORS: Record<MarkerKind, string> = {
  AVAILABLE: "#16a34a",
  LIMITED: "#eab308",
  FULL: "#dc2626",
  CLOSED: "#6b7280",
  UNKNOWN: "#6b7280",
  PRIVATE: "#2563eb",
};

interface Props {
  center?: [number, number];
  markers?: MapMarker[];
  polylines?: MapPolyline[];
  /** Destination / picked point, drawn as a ring. */
  pin?: { lat: number; lon: number } | null;
  originPin?: { lat: number; lon: number } | null;
  pendingPin?: { lat: number; lon: number } | null;
  selectedId?: string | null;
  onMarkerClick?: (id: string) => void;
  onMapClick?: (lat: number, lon: number) => void;
  height?: number | string;
}

function ClickHandler({ onClick }: { onClick: (lat: number, lon: number) => void }) {
  useMapEvents({ click: (e) => onClick(e.latlng.lat, e.latlng.lng) });
  return null;
}

function Recenter({ center }: { center: [number, number] }) {
  const map = useMap();
  const [lat, lon] = center;
  useEffect(() => {
    map.setView([lat, lon]);
  }, [map, lat, lon]);
  return null;
}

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
        <Polyline key={route.id} positions={route.positions} pathOptions={{ color: "#2563eb", weight: 5, className: "walking-route-path" }} />
      ))}
      {markers.map((m) => (
        <Marker
          key={m.id}
          position={[m.lat, m.lon]}
          icon={icons[m.id === selectedId ? `${m.kind}:sel` : m.kind]}
          eventHandlers={{ click: () => onMarkerClick?.(m.id) }}
        >
          <Popup><div>{m.label}</div></Popup>
        </Marker>
      ))}
    </MapContainer>
  );
}
