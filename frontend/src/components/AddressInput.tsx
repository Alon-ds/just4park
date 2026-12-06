import { useEffect, useId, useRef, useState } from "react";
import { geocodingApi, type GeocodingResult } from "../api/services";
import { he } from "../i18n/he";
import { filterPlaces } from "../lib/places";

export interface AddressInputProps {
  value: string;
  onChange: (label: string, coords: { lat: number; lon: number } | null) => void;
  placeholder?: string;
  ariaLabel?: string;
  autoFocus?: boolean;
}

// Provider suggestions are preferred. The curated list remains an offline fallback.
export function AddressInput({ value, onChange, placeholder, ariaLabel, autoFocus }: AddressInputProps) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [remoteSuggestions, setRemoteSuggestions] = useState<GeocodingResult[]>([]);
  const [resolving, setResolving] = useState(false);
  const [lookupFailed, setLookupFailed] = useState(false);
  const requestId = useRef(0);
  const listId = useId();

  // Follow external changes to the value prop (e.g. the parent resets the field).
  useEffect(() => {
    setText(value);
    setActiveIndex(-1);
  }, [value]);

  useEffect(() => {
    const request = ++requestId.current;
    const controller = new AbortController();
    setRemoteSuggestions([]);
    setLookupFailed(false);
    if (!open || text.trim().length < 3) return () => controller.abort();
    const timer = window.setTimeout(() => {
      void geocodingApi.suggest(text.trim(), controller.signal)
        .then((result) => {
          if (request === requestId.current) {
            setRemoteSuggestions(result.results);
            setLookupFailed(false);
          }
        })
        .catch(() => {
          if (request === requestId.current) {
            setRemoteSuggestions([]);
            setLookupFailed(true);
          }
        });
    }, 350);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [text, open]);

  const localSuggestions = filterPlaces(text);
  const suggestions = open
    ? remoteSuggestions.length > 0
      ? remoteSuggestions.map((place, index) => ({
          id: place.place_id ?? `remote-${index}`,
          name: place.label,
          lat: place.lat ?? 0,
          lon: place.lon ?? 0,
          placeId: place.place_id,
        }))
      : localSuggestions.map((place) => ({ ...place, placeId: null }))
    : [];
  const expanded = suggestions.length > 0;

  function handleChange(next: string) {
    setText(next);
    setOpen(true);
    setActiveIndex(-1);
    onChange(next, null);
  }

  async function handleSelect(place: (typeof suggestions)[number]) {
    const request = ++requestId.current;
    let coords = { lat: place.lat, lon: place.lon };
    if (place.placeId) {
      setResolving(true);
      try {
        const resolved = await geocodingApi.resolve(place.placeId);
        if (request !== requestId.current) return;
        if (resolved.lat === null || resolved.lon === null) return;
        coords = { lat: resolved.lat, lon: resolved.lon };
      } catch {
        return;
      } finally {
        if (request === requestId.current) setResolving(false);
      }
    }
    if (request !== requestId.current) return;
    setText(place.name);
    setOpen(false);
    setActiveIndex(-1);
    onChange(place.name, coords);
  }

  async function resolveTypedAddress() {
    if (text.trim().length < 3) return;
    const request = ++requestId.current;
    setResolving(true);
    try {
      const result = await geocodingApi.forward(text.trim());
      if (request !== requestId.current) return;
      setRemoteSuggestions(result.results);
      setLookupFailed(false);
      setOpen(true);
      setActiveIndex(result.results.length === 1 ? 0 : -1);
    } catch {
      if (request === requestId.current) setLookupFailed(true);
    } finally {
      if (request === requestId.current) setResolving(false);
    }
  }

  return (
    <div className="address-input">
      <input
        type="text"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={expanded}
        aria-controls={expanded ? listId : undefined}
        aria-activedescendant={expanded && suggestions[activeIndex] ? `${listId}-${suggestions[activeIndex].id}` : undefined}
        aria-label={ariaLabel}
        autoFocus={autoFocus}
        placeholder={placeholder ?? he.search.addressPlaceholder}
        value={text}
        onChange={(e) => handleChange(e.target.value)}
        onFocus={() => { setOpen(true); setActiveIndex(-1); }}
        onBlur={() => { setOpen(false); setActiveIndex(-1); }}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            setOpen(false);
            setActiveIndex(-1);
          } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            const options = suggestions;
            if (options.length === 0) return;
            e.preventDefault();
            setOpen(true);
            setActiveIndex((i) => e.key === "ArrowDown"
              ? Math.min(i + 1, options.length - 1)
              : i < 0 ? options.length - 1 : Math.max(i - 1, 0));
          } else if (e.key === "Enter") {
            e.preventDefault();
            const active = suggestions[activeIndex];
            if (active) void handleSelect(active);
            else void resolveTypedAddress();
          }
        }}
      />
      {resolving && <p className="muted small" role="status">{he.common.loading}</p>}
      {import.meta.env.DEV && lookupFailed && localSuggestions.length > 0 && (
        <p className="muted small">{he.search.limitedLocalPlaces}</p>
      )}
      {open && text.length >= 2 && suggestions.length === 0 && (
        <p className="muted small" style={{ margin: "0.25rem 0" }}>{he.search.noSuggestions}</p>
      )}
      {expanded && (
        <ul id={listId} role="listbox" className="address-suggestions">
          {suggestions.map((place, index) => (
            <li
              key={place.id}
              id={`${listId}-${place.id}`}
              role="option"
              aria-selected={index === activeIndex}
              style={index === activeIndex ? { background: "var(--primary-soft)" } : undefined}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => void handleSelect(place)}
            >
              {place.name}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
