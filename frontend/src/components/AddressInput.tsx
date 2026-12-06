import { useEffect, useId, useRef, useState } from "react";
import { he } from "../i18n/he";
import { filterPlaces } from "../lib/places";

export interface AddressInputProps {
  value: string;
  onChange: (label: string, coords: { lat: number; lon: number } | null) => void;
  placeholder?: string;
}

export function AddressInput({ value, onChange, placeholder }: AddressInputProps) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setText(value);
  }, [value]);

  const suggestions = open ? filterPlaces(text) : [];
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
    setActiveIndex(0);
    onChange(name, { lat, lon });
  }

  function clampIndex(index: number, len: number): number {
    if (len === 0) return 0;
    return ((index % len) + len) % len;
  }

  return (
    <div className="address-input">
      <input
        ref={inputRef}
        type="text"
        dir="rtl"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-activedescendant={expanded ? `${listId}-${clampIndex(activeIndex, suggestions.length)}` : undefined}
        placeholder={placeholder ?? he.search.addressPlaceholder}
        value={text}
        onChange={(e) => handleChange(e.target.value)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            setOpen(false);
            return;
          }
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setOpen(true);
            const list = filterPlaces(text);
            if (list.length) {
              setActiveIndex((index) => (index + 1) % list.length);
            }
            return;
          }
          if (e.key === "ArrowUp") {
            e.preventDefault();
            setOpen(true);
            const list = filterPlaces(text);
            if (list.length) {
              setActiveIndex((index) => (index - 1 + list.length) % list.length);
            }
            return;
          }
          if ((e.key === "Enter" || e.key === "Tab") && expanded && text.trim()) {
            if (e.key === "Enter") e.preventDefault();
            const place = suggestions[clampIndex(activeIndex, suggestions.length)];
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
              aria-selected={index === clampIndex(activeIndex, suggestions.length)}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => handleSelect(place.name, place.lat, place.lon)}
              onTouchEnd={(e) => {
                e.preventDefault();
                handleSelect(place.name, place.lat, place.lon);
              }}
            >
              {place.name}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
