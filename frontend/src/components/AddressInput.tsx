import { useEffect, useId, useState } from "react";
import { he } from "../i18n/he";
import { filterPlaces } from "../lib/places";

export interface AddressInputProps {
  value: string;
  onChange: (label: string, coords: { lat: number; lon: number } | null) => void;
  placeholder?: string;
  ariaLabel?: string;
  autoFocus?: boolean;
}

// Free-text destination field with a suggestion dropdown built from the curated PLACES list.
// Coordinates are only reported when the user picks a suggestion; typing or clearing reports null.
export function AddressInput({ value, onChange, placeholder, ariaLabel, autoFocus }: AddressInputProps) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const listId = useId();

  // Follow external changes to the value prop (e.g. the parent resets the field).
  useEffect(() => {
    setText(value);
    setActiveIndex(-1);
  }, [value]);

  const suggestions = open ? filterPlaces(text) : [];
  const expanded = suggestions.length > 0;

  function handleChange(next: string) {
    setText(next);
    setOpen(true);
    setActiveIndex(-1);
    onChange(next, null);
  }

  function handleSelect(name: string, lat: number, lon: number) {
    setText(name);
    setOpen(false);
    setActiveIndex(-1);
    onChange(name, { lat, lon });
  }

  return (
    <div className="address-input">
      <input
        type="text"
        dir="rtl"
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
            const options = filterPlaces(text);
            if (options.length === 0) return;
            e.preventDefault();
            setOpen(true);
            setActiveIndex((i) => e.key === "ArrowDown"
              ? Math.min(i + 1, options.length - 1)
              : i < 0 ? options.length - 1 : Math.max(i - 1, 0));
          } else if (e.key === "Enter" && expanded) {
            e.preventDefault();
            const active = suggestions[activeIndex];
            if (active) handleSelect(active.name, active.lat, active.lon);
          }
        }}
      />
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
              onClick={() => handleSelect(place.name, place.lat, place.lon)}
            >
              {place.name}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
