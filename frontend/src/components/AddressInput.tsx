import { useEffect, useId, useMemo, useState } from "react";
import { he } from "../i18n/he";
import { filterPlaces } from "../lib/places";

export interface AddressInputProps {
  value: string;
  onChange: (label: string, coords: { lat: number; lon: number } | null) => void;
  placeholder?: string;
}

// Free-text destination field with a suggestion dropdown built from the curated PLACES list.
// Coordinates are only reported when the user picks a suggestion; typing or clearing reports null.
export function AddressInput({ value, onChange, placeholder }: AddressInputProps) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const listId = useId();

  // Follow external changes to the value prop (e.g. the parent resets the field).
  useEffect(() => {
    setText(value);
  }, [value]);

  const matchingSuggestions = useMemo(() => filterPlaces(text), [text]);
  const suggestions = open ? matchingSuggestions : [];
  const expanded = suggestions.length > 0;

  function handleChange(next: string) {
    setText(next);
    setOpen(true);
    setActiveIndex(0);
    onChange(next, null);
  }

  function handleSelect(name: string, lat: number, lon: number) {
    setText(name);
    setOpen(false);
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
        aria-controls={listId}
        aria-activedescendant={expanded ? `${listId}-${Math.min(activeIndex, suggestions.length - 1)}` : undefined}
        placeholder={placeholder ?? he.search.addressPlaceholder}
        value={text}
        onChange={(e) => handleChange(e.target.value)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if (e.key === "ArrowDown" && matchingSuggestions.length) {
            e.preventDefault();
            setOpen(true);
            setActiveIndex((index) => (index + 1) % matchingSuggestions.length);
          }
          if (e.key === "ArrowUp" && matchingSuggestions.length) {
            e.preventDefault();
            setOpen(true);
            setActiveIndex((index) => (index - 1 + matchingSuggestions.length) % matchingSuggestions.length);
          }
          if (e.key === "Enter" && expanded && text.trim()) {
            e.preventDefault();
            const place = suggestions[Math.min(activeIndex, suggestions.length - 1)];
            handleSelect(place.name, place.lat, place.lon);
          }
        }}
      />
      {expanded && (
        <ul id={listId} role="listbox" className="address-input__options">
          {suggestions.map((place, index) => (
            <li
              id={`${listId}-${index}`}
              key={place.id}
              role="option"
              aria-selected={index === activeIndex}
              // Keep focus in the input so the blur handler does not close the list first.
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
