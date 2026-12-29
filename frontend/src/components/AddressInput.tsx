import { useEffect, useId, useRef, useState } from "react";
import { voiceApi } from "../api/services";
import { he } from "../i18n/he";
import { filterPlaces, type Place } from "../lib/places";
import { voiceHe } from "../lib/voice";
import { chosenPlace, type PlacePoint } from "../lib/voiceResolution";
import { OtherPlaces } from "./OtherPlaces";
import { relatedPlaces, resolveTypedDestination, typedDestinationText } from "../lib/voiceCommand";

/** A latitude and longitude pair. */
type Coords = { lat: number; lon: number };

/** Props of the destination field. */
export interface AddressInputProps {
  /** The current text (controlled by the parent). */
  value: string;
  /** Reports the text and, when a place was chosen, its coordinates (null while typing). */
  onChange: (label: string, coords: Coords | null) => void;
  /** Placeholder text. */
  placeholder?: string;
  /** Accessible name of the input. */
  ariaLabel?: string;
  /** Focus the input on mount. */
  autoFocus?: boolean;
  /** DOM id of the input. */
  id?: string;
  /** Apply a confidently recognised place by default, without waiting for a click on a suggestion. */
  autoResolve?: boolean;
  /** With autoResolve: whether `value` already has coordinates (it may be set outside this field). */
  confirmed?: boolean;
  /** The driver's position, when known: it chooses between places of the same name. */
  near?: Coords;
}

/** How long typing must pause (ms) before the text is matched to a known place. */
const AUTO_RESOLVE_PAUSE_MS = 350;
/** Shortest text (characters) worth sending to the server to look up. */
const MIN_REMOTE_LENGTH = 3;

/** The note shown under the field: searching, a guess to confirm, a message, an applied choice, or choices. */
type Hint =
  | { kind: "searching" }
  | { kind: "guess"; label: string; coords: Coords }
  | { kind: "note"; text: string }
  /** The server's choice is in use; what it is and what else it could have been. */
  | { kind: "applied"; place: PlacePoint; note: string | null; others: PlacePoint[] }
  /** Several places fit, and only the driver knows which. */
  | { kind: "choices"; places: Place[] }
  | null;

/**
 * Free-text destination field with a suggestion dropdown built from the curated PLACES list,
 * and an optional server lookup for other places.
 */
// Free-text destination field with a suggestion dropdown built from the curated PLACES list.
// Coordinates are reported when the user picks a suggestion or, with `autoResolve`, when the typed
// text means one known place; typing or clearing reports null.
export function AddressInput({ value, onChange, placeholder, ariaLabel, autoFocus, id, autoResolve = false, confirmed = false, near }: AddressInputProps) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [hint, setHint] = useState<Hint>(null);
  // Typing paused without a match: only then is "no results" true rather than premature.
  const [paused, setPaused] = useState(false);
  // "Change" was pressed and nothing typed yet: every place is offered, and the current destination
  // (which may come from voice, the map or a swap) stays in force until the text changes.
  const [changing, setChanging] = useState(false);
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const changeRef = useRef<HTMLButtonElement>(null);
  const textRef = useRef(value);
  const timerRef = useRef<ReturnType<typeof setTimeout>>();
  const lookupRef = useRef<AbortController | null>(null);
  // Only the driver's own words are ever looked up, once per text unless Enter asks again.
  const typedRef = useRef(false);
  const unresolvedRef = useRef(false);
  // What a pause replaced, in case the driver was only pausing.
  const rewrittenRef = useRef<{ typed: string; label: string } | null>(null);
  const focusChangeRef = useRef(false);

  const hasDestination = autoResolve && confirmed && text !== "";
  const chosen = hasDestination && !changing;

  /** A newer text, choice or unmount always wins over a pending pause or lookup. */
  function cancelPending() {
    clearTimeout(timerRef.current);
    lookupRef.current?.abort();
    lookupRef.current = null;
  }

  // Follow external changes to the value prop (e.g. the parent resets the field).
  useEffect(() => {
    if (value !== textRef.current) {
      cancelPending();
      setHint(null);
      setChanging(false);
      typedRef.current = false;
      unresolvedRef.current = false;
      rewrittenRef.current = null;
    }
    textRef.current = value;
    setText(value);
    setActiveIndex(-1);
  }, [value]);

  useEffect(() => cancelPending, []);

  // After answering a question its buttons disappear; keep keyboard focus next to the result.
  useEffect(() => {
    if (chosen && focusChangeRef.current) changeRef.current?.focus();
    focusChangeRef.current = false;
  }, [chosen]);

  let suggestions = open && !chosen ? filterPlaces(changing ? "" : text) : [];
  if (autoResolve && open && !chosen && suggestions.length === 0) {
    const destination = typedDestinationText(text);
    if (destination) suggestions = filterPlaces(destination);
    if (suggestions.length === 0) suggestions = relatedPlaces(text);
  }
  if (hint?.kind === "choices" && !chosen) suggestions = hint.places;
  const expanded = suggestions.length > 0;

  /** Sets the shown text and resets the highlighted suggestion. */
  function update(next: string) {
    textRef.current = next;
    setText(next);
    setActiveIndex(-1);
    setChanging(false);
    rewrittenRef.current = null;
  }

  /** Handles typing: reports the text with no coordinates, and schedules matching after a pause. */
  function handleChange(input: string) {
    cancelPending();
    const rewritten = rewrittenRef.current;
    // Continuing after a pause extends the driver's own words, not the name that replaced them.
    const next = rewritten && input.startsWith(rewritten.label)
      ? rewritten.typed + input.slice(rewritten.label.length)
      : input;
    update(next);
    setOpen(true);
    setHint(null);
    setPaused(false);
    typedRef.current = true;
    unresolvedRef.current = true;
    onChange(next, null);
    if (autoResolve) {
      timerRef.current = setTimeout(() => { if (!applyKnownPlace(true)) setPaused(true); }, AUTO_RESOLVE_PAUSE_MS);
    }
  }

  /** Applies a chosen place: shows its name and reports its coordinates, with an optional note and alternatives. */
  function handleSelect(name: string, lat: number, lon: number, note: string | null = null, others: PlacePoint[] = []) {
    cancelPending();
    update(name);
    setOpen(false);
    setHint(note || others.length > 0 ? { kind: "applied", place: { name, lat, lon }, note, others } : null);
    typedRef.current = false;
    unresolvedRef.current = false;
    onChange(name, { lat, lon });
  }

  /** While the driver may still be typing only a full name is applied; a part of a name waits until they are done. */
  function applyKnownPlace(stillTyping: boolean): boolean {
    const typed = textRef.current;
    const found = resolveTypedDestination(typed);
    if (!found || (stillTyping && found.confidence !== "high")) return false;
    handleSelect(found.place.name, found.place.lat, found.place.lon);
    if (stillTyping) rewrittenRef.current = { typed, label: found.place.name };
    return true;
  }

  /** The driver is done typing (Enter, or left the field). */
  function finishTyping() {
    cancelPending();
    if (!applyKnownPlace(false)) void lookUp();
  }

  /** Asks the server to resolve the typed text; applies a sure match, asks about a guess, or shows the choices. */
  async function lookUp() {
    const destination = typedDestinationText(textRef.current).slice(0, 200);
    if (destination.length < MIN_REMOTE_LENGTH) return;
    unresolvedRef.current = false;
    const controller = new AbortController();
    lookupRef.current = controller;
    setHint({ kind: "searching" });
    let next: Hint = null;
    try {
      const r = await voiceApi.resolve(destination, controller.signal, near);
      if (controller.signal.aborted) return;
      const found = chosenPlace(r, destination);
      if (found) {
        const { name, lat, lon } = found.place;
        if (!found.mustAsk) {
          handleSelect(name, lat, lon, found.note, found.alternatives);
          return;
        }
        next = { kind: "guess", label: name, coords: { lat, lon } };
      } else if (r.status === "ambiguous" && r.candidates.length > 0) {
        const places = r.candidates.map((c, i) => ({ id: `choice-${i}`, name: c.label, lat: c.latitude, lon: c.longitude }));
        next = { kind: "choices", places };
      } else if (r.status === "out_of_area") {
        next = { kind: "note", text: voiceHe.outOfArea };
      }
    } catch {
      // The resolver is optional: suggestions and the map still work without it.
      if (controller.signal.aborted) return;
    }
    lookupRef.current = null;
    setPaused(true);
    setHint(next);
  }

  /** Re-opens a chosen destination for editing (selects the text and shows all places). */
  function edit() {
    cancelPending();
    rewrittenRef.current = null;
    // A note about the current destination stays true while it is still in force.
    if (chosen) setChanging(true);
    else setHint(null);
    setOpen(true);
    inputRef.current?.focus();
    // Selected text is replaced by the first key, so changing never starts with deleting.
    inputRef.current?.select();
  }

  return (
    <div className={`address-input${chosen ? " is-chosen" : ""}`}>
      <div className="address-field">
        {chosen && (
          <svg className="address-check" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" /><path d="m7 12.5 3.4 3.4L17 9" /></svg>
        )}
        <input
          ref={inputRef}
          id={id}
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
          onFocus={() => { if (!chosen) setOpen(true); setActiveIndex(-1); }}
          onBlur={() => {
            setOpen(false);
            setActiveIndex(-1);
            setChanging(false);
            rewrittenRef.current = null;
            if (autoResolve && !hasDestination && unresolvedRef.current) finishTyping();
          }}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              if (hint?.kind === "choices") setHint(null);
              setOpen(false);
              setActiveIndex(-1);
              setChanging(false);
            } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              const options = expanded ? suggestions : filterPlaces(text);
              if (options.length === 0) return;
              e.preventDefault();
              // Choosing from the list: do not close it under the driver.
              clearTimeout(timerRef.current);
              setOpen(true);
              setActiveIndex((i) => e.key === "ArrowDown"
                ? Math.min(i + 1, options.length - 1)
                : i < 0 ? options.length - 1 : Math.max(i - 1, 0));
            } else if (e.key === "Enter") {
              const active = suggestions[activeIndex];
              if (expanded) e.preventDefault();
              if (active) {
                handleSelect(active.name, active.lat, active.lon);
              } else if (changing) {
                // Nothing was changed: back to the current destination.
                e.preventDefault();
                setChanging(false);
                setOpen(false);
              } else if (autoResolve && !chosen && text.trim()) {
                // First Enter sets the destination; once it is set, Enter submits the search.
                e.preventDefault();
                if (typedRef.current) finishTyping();
              }
            }
          }}
        />
        {chosen && (
          <button ref={changeRef} type="button" className="address-change" onClick={edit}>
            {he.search.changeDestination}<span className="sr-only"> {he.search.destination}</span>
          </button>
        )}
      </div>
      {/* Always present, so that screen readers announce every change of its text. */}
      {autoResolve && (
        <span className="sr-only" aria-live="polite" data-testid="destination-status">
          {hint?.kind === "searching" ? he.search.searching : chosen ? he.search.destinationSet(text) : ""}
        </span>
      )}
      {hint?.kind === "searching" && <p className="address-hint" aria-hidden="true">{he.search.searching}</p>}
      {hint?.kind === "note" && <p className="address-hint" aria-live="polite">{hint.text}</p>}
      {hint?.kind === "applied" && hint.note && <p className="address-hint" aria-live="polite">{hint.note}</p>}
      {hint?.kind === "applied" && (
        <OtherPlaces
          places={hint.others}
          onPick={(other) => {
            // The first choice stays one tap away.
            const others = [hint.place, ...hint.others.filter((o) => o !== other)];
            handleSelect(other.name, other.lat, other.lon, null, others);
          }}
        />
      )}
      {hint?.kind === "choices" && <p className="address-hint" aria-live="polite">{voiceHe.pickOne}</p>}
      {hint?.kind === "guess" && (
        <div className="address-guess" role="group" aria-label={he.search.destination}>
          <p aria-live="polite">{he.search.didYouMean(hint.label)}</p>
          <button
            type="button"
            className="address-yes"
            onClick={() => { focusChangeRef.current = true; handleSelect(hint.label, hint.coords.lat, hint.coords.lon); }}
          >
            {he.common.yes}
          </button>
          <button type="button" className="address-change" onClick={edit}>{he.search.changeDestination}</button>
        </div>
      )}
      {open && !chosen && !hint && text.length >= 2 && suggestions.length === 0 && (!autoResolve || paused) && (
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
