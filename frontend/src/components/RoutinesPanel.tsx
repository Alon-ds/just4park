import { useState } from "react";
import type { FormEvent } from "react";
import { errorMessage } from "../api/client";
import { routinesApi } from "../api/services";
import { he } from "../i18n/he";
import { PLACES } from "../lib/places";
import { routineDestinationName } from "../lib/suggestion";
import { jerusalemWeekday } from "../lib/time";
import type { Routine, RoutineCreate, ParkingKind, SavedLocation } from "../types";

/** Hebrew texts of the routines panel. */
const t = he.routines;
/** Place id that means a custom point instead of a known place. */
const CUSTOM = "custom";

/** The form state while editing an existing routine. */
interface EditState {
  id: string;
  label: string;
  placeId: string;
  customLat: number | null;
  customLon: number | null;
  daysOfWeek: number[];
  time: string;
  hasOrigin: boolean;
  originLabel: string;
  durationMinutes: string;
  maxBudgetAgorot: string;
  radiusM: string;
  parkingKind: "" | "public" | "private" | "both";
}

/** The form state while adding a new routine. */
interface AddState {
  label: string;
  placeId: string;
  daysOfWeek: number[];
  time: string;
  hasOrigin: boolean;
  originLabel: string;
  durationMinutes: string;
  maxBudgetAgorot: string;
  radiusM: string;
  parkingKind: "" | "public" | "private" | "both";
}

/** Starting values for a new routine: no days selected, 08:30, the first known place. */
function defaultAddState(): AddState {
  return {
    label: "",
    placeId: PLACES[0].id,
    daysOfWeek: [],
    time: "08:30",
    hasOrigin: false,
    originLabel: "",
    durationMinutes: "",
    maxBudgetAgorot: "",
    radiusM: "",
    parkingKind: "",
  };
}

/** Converts a saved routine to form state, recognising a known place by its coordinates. */
function editingFromRoutine(r: Routine): EditState {
  const knownPlace = PLACES.find(
    (p) => Math.abs(p.lat - r.destination_lat) < 0.001 && Math.abs(p.lon - r.destination_lon) < 0.001,
  );
  return {
    id: r.id,
    label: r.label,
    placeId: knownPlace ? knownPlace.id : CUSTOM,
    customLat: knownPlace ? null : r.destination_lat,
    customLon: knownPlace ? null : r.destination_lon,
    daysOfWeek: r.days_of_week ?? [r.day_of_week],
    time: r.departure_time.slice(0, 5),
    hasOrigin: r.origin_lat !== null,
    originLabel: "",
    durationMinutes: r.duration_minutes !== null ? String(r.duration_minutes) : "",
    maxBudgetAgorot: r.max_budget_agorot !== null ? String(r.max_budget_agorot) : "",
    radiusM: r.radius_m !== null ? String(r.radius_m) : "",
    parkingKind: r.parking_kind ?? "",
  };
}

/**
 * Converts form state to the request body. Returns null when no destination can be determined.
 * Without a chosen days selection it uses today's weekday; origin coordinates are sent only
 * when a new origin was selected.
 */
function buildPayload(
  state: EditState | AddState,
  picked: { lat: number; lon: number } | null,
  locations: SavedLocation[] = [],
): RoutineCreate | null {
  const place = PLACES.find((p) => p.id === state.placeId);
  const dest =
    state.placeId === CUSTOM && "customLat" in state && state.customLat !== null && state.customLon !== null
      ? { lat: state.customLat, lon: state.customLon }
      : state.placeId === CUSTOM && picked
        ? picked
        : place
          ? { lat: place.lat, lon: place.lon }
          : null;
  if (!dest) return null;
  const days = state.daysOfWeek.length > 0 ? state.daysOfWeek : [jerusalemWeekday(new Date())];
  const payload: RoutineCreate = {
    label: state.label.trim() || (place ? place.name : ""),
    destination_lat: dest.lat,
    destination_lon: dest.lon,
    day_of_week: days[0],
    departure_time: state.time,
    days_of_week: days,
    duration_minutes: state.durationMinutes !== "" ? Number(state.durationMinutes) : null,
    max_budget_agorot: state.maxBudgetAgorot !== "" ? Number(state.maxBudgetAgorot) : null,
    radius_m: state.radiusM !== "" ? Number(state.radiusM) : null,
    parking_kind: state.parkingKind !== "" ? (state.parkingKind as ParkingKind) : null,
  };
  if (!state.hasOrigin) {
    payload.origin_lat = null;
    payload.origin_lon = null;
  } else {
    // Without a new selection the pair is omitted, so the server keeps the stored origin.
    const loc = locations.find((l) => l.id === state.originLabel);
    if (loc) {
      payload.origin_lat = loc.lat;
      payload.origin_lon = loc.lon;
    }
  }
  return payload;
}

/** Props of the routines panel. */
interface Props {
  routines: Routine[];
  onChange: (routines: Routine[]) => void;
  /** A point picked on the map, used as a custom destination. */
  picked: { lat: number; lon: number } | null;
  /** Error from loading the routines, shown in the panel. */
  loadError?: string | null;
  savedLocations?: SavedLocation[];
}

/** Panel to list, add, edit, duplicate, enable and delete the user's recurring parking routines. */
export function RoutinesPanel({ routines, onChange, picked, loadError, savedLocations = [] }: Props) {
  const [add, setAdd] = useState<AddState>(defaultAddState);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<EditState | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  /** Turns a routine on or off. */
  async function toggleEnabled(r: Routine) {
    setBusy(true);
    setError(null);
    try {
      const updated = await routinesApi.update(r.id, {
        label: r.label,
        destination_lat: r.destination_lat,
        destination_lon: r.destination_lon,
        day_of_week: r.day_of_week,
        departure_time: r.departure_time,
        enabled: !r.enabled,
        days_of_week: r.days_of_week,
        duration_minutes: r.duration_minutes,
        max_budget_agorot: r.max_budget_agorot,
        radius_m: r.radius_m,
        parking_kind: r.parking_kind,
      });
      onChange(routines.map((x) => (x.id === updated.id ? updated : x)));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Saves the edited routine. */
  async function saveEdit(e: FormEvent) {
    e.preventDefault();
    if (!editing) return;
    const payload = buildPayload(editing, picked, savedLocations);
    if (!payload) {
      setError(he.search.chooseSuggestedDestination);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await routinesApi.update(editing.id, {
        ...payload,
        enabled: routines.find((r) => r.id === editing.id)?.enabled ?? true,
      });
      onChange(routines.map((r) => (r.id === updated.id ? updated : r)));
      setEditing(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Creates a routine from the add form. */
  async function addRoutine(e: FormEvent) {
    e.preventDefault();
    const payload = buildPayload(add, picked, savedLocations);
    if (!payload) {
      setError(he.search.chooseSuggestedDestination);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await routinesApi.create(payload);
      onChange([...routines, created]);
      setAdd(defaultAddState());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Creates a copy of a routine. */
  async function duplicate(r: Routine) {
    setBusy(true);
    setError(null);
    try {
      const created = await routinesApi.create({
        label: r.label ? `${r.label}${t.duplicateSuffix}` : "",
        destination_lat: r.destination_lat,
        destination_lon: r.destination_lon,
        day_of_week: r.day_of_week,
        departure_time: r.departure_time.slice(0, 5),
        days_of_week: r.days_of_week,
        duration_minutes: r.duration_minutes,
        max_budget_agorot: r.max_budget_agorot,
        radius_m: r.radius_m,
        parking_kind: r.parking_kind,
        origin_lat: r.origin_lat,
        origin_lon: r.origin_lon,
      });
      onChange([...routines, created]);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Deletes a routine. */
  async function remove(id: string) {
    setError(null);
    setConfirmDeleteId(null);
    try {
      await routinesApi.remove(id);
      onChange(routines.filter((x) => x.id !== id));
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const sorted = [...routines].sort(
    (a, b) => a.day_of_week - b.day_of_week || a.departure_time.localeCompare(b.departure_time),
  );

  /** Adds the day to the selection, or removes it if already selected (kept sorted). */
  function toggleDay(
    current: number[],
    day: number,
    setState: (days: number[]) => void,
  ) {
    if (current.includes(day)) {
      setState(current.filter((d) => d !== day));
    } else {
      setState([...current, day].sort((a, b) => a - b));
    }
  }

  /** Renders the weekday checkboxes. */
  function renderDaysCheckboxes(
    selected: number[],
    onChange: (days: number[]) => void,
  ) {
    return (
      <fieldset>
        <legend>{t.daysLabel}</legend>
        <div className="row" style={{ flexWrap: "wrap", gap: "0.4rem" }}>
          {t.daysShort.map((d, i) => (
            <label key={i} style={{ fontSize: "0.85rem" }}>
              <input
                type="checkbox"
                checked={selected.includes(i)}
                onChange={() => toggleDay(selected, i, onChange)}
              />
              {d}
            </label>
          ))}
        </div>
      </fieldset>
    );
  }

  /** Renders the choice of where the routine starts. */
  function renderOriginSelector(
    hasOrigin: boolean,
    originLabel: string,
    setHasOrigin: (v: boolean) => void,
    setOriginLabel: (v: string) => void,
  ) {
    return (
      <div className="stack" style={{ gap: "0.25rem" }}>
        <label>
          <input type="checkbox" checked={hasOrigin} onChange={(e) => setHasOrigin(e.target.checked)} />
          {t.originLabel}
        </label>
        {hasOrigin && savedLocations.length > 0 && (
          <select value={originLabel} onChange={(e) => setOriginLabel(e.target.value)}>
            <option value="">{t.originNone}</option>
            {savedLocations.map((loc) => (
              <option key={loc.id} value={loc.id}>
                {loc.slot ? (loc.slot === "home" ? he.origin.home : he.origin.work) : loc.name}
              </option>
            ))}
          </select>
        )}
        {hasOrigin && savedLocations.length === 0 && (
          <p className="muted small">{he.savedLocations.storedLocally}</p>
        )}
      </div>
    );
  }

  return (
    <section className="card stack" aria-labelledby="routines-heading">
      <h2 id="routines-heading">{t.title}</h2>
      {loadError && <p className="error">{loadError}</p>}
      {sorted.length === 0 && !loadError && (
        <div className="muted small" style={{ padding: "1rem 0" }}>
          <p>{t.none}</p>
          <p>{t.emptyGuide}</p>
        </div>
      )}
      <ul className="plain">
        {sorted.map((r) => {
          const days = r.days_of_week ?? [r.day_of_week];
          const dayLabels = days.map((d) => t.daysShort[d]).join(", ");
          return (
            <li
              className="routine-row"
              key={r.id}
              data-testid="routine-item"
              style={!r.enabled ? { opacity: 0.5 } : undefined}
            >
              <span>
                <strong>{r.label || routineDestinationName(r).replace(/^\u05dc/, "")}</strong>
                {" · "}
                {dayLabels} {t.at}
                {r.departure_time.slice(0, 5)}
                {!r.enabled && (
                  <span className="badge sample" style={{ marginRight: "0.4rem" }}>{t.disabled}</span>
                )}
              </span>
              <div className="booking-actions">
                <button type="button" className="link" onClick={() => { setEditing(editingFromRoutine(r)); setError(null); }}>
                  {t.edit}
                </button>
                <button type="button" className="link" onClick={() => void duplicate(r)} disabled={busy}>
                  {t.duplicate}
                </button>
                <button type="button" className="link" onClick={() => void toggleEnabled(r)} disabled={busy}>
                  {r.enabled ? t.disable : t.enable}
                </button>
                {confirmDeleteId === r.id ? (
                  <>
                    <button type="button" className="danger" onClick={() => void remove(r.id)}>
                      {t.confirmDelete}
                    </button>
                    <button type="button" className="secondary" onClick={() => setConfirmDeleteId(null)}>
                      {t.cancel}
                    </button>
                  </>
                ) : (
                  <button type="button" className="link" onClick={() => setConfirmDeleteId(r.id)}>
                    {t.remove}
                  </button>
                )}
              </div>
            </li>
          );
        })}
      </ul>

      {editing && (
        <form className="card stack" onSubmit={saveEdit} aria-label={t.edit}>
          <h3>{t.edit}</h3>
          <label>
            {t.label}
            <input
              value={editing.label}
              maxLength={60}
              onChange={(e) => setEditing({ ...editing, label: e.target.value })}
            />
          </label>
          <label>
            {t.destination}
            <select
              value={editing.placeId}
              onChange={(e) => setEditing({ ...editing, placeId: e.target.value })}
            >
              {PLACES.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
              {editing.placeId === CUSTOM && (
                <option value={CUSTOM}>{he.search.pickOnMap}</option>
              )}
            </select>
          </label>
          {renderDaysCheckboxes(
            editing.daysOfWeek,
            (days) => setEditing({ ...editing, daysOfWeek: days }),
          )}
          <label>
            {t.time}
            <input
              type="time"
              required
              value={editing.time}
              onChange={(e) => setEditing({ ...editing, time: e.target.value })}
            />
          </label>
          {renderOriginSelector(
            editing.hasOrigin,
            editing.originLabel,
            (v) => setEditing({ ...editing, hasOrigin: v, originLabel: v ? editing.originLabel : "" }),
            (v) => setEditing({ ...editing, originLabel: v }),
          )}
          <div className="row">
            <label>
              {t.durationLabel}
              <input
                type="number"
                min="15"
                max="1440"
                step="15"
                value={editing.durationMinutes}
                placeholder="-"
                onChange={(e) => setEditing({ ...editing, durationMinutes: e.target.value })}
              />
            </label>
            <label>
              {t.budgetLabel}
              <input
                type="number"
                min="0"
                step="1"
                value={editing.maxBudgetAgorot}
                placeholder="-"
                onChange={(e) => setEditing({ ...editing, maxBudgetAgorot: e.target.value })}
              />
            </label>
          </div>
          <div className="booking-actions">
            <button type="submit" disabled={busy}>{t.saveChanges}</button>
            <button type="button" className="secondary" onClick={() => setEditing(null)}>{t.cancel}</button>
          </div>
        </form>
      )}

      {error && <p className="error" role="alert">{error}</p>}

      <form className="stack" onSubmit={addRoutine}>
        <h3>{t.add}</h3>
        <label>
          {t.label}
          <input value={add.label} maxLength={60} onChange={(e) => setAdd({ ...add, label: e.target.value })} />
        </label>
        <label>
          {t.destination}
          <select value={add.placeId} onChange={(e) => setAdd({ ...add, placeId: e.target.value })}>
            {PLACES.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
            {picked && <option value={CUSTOM}>{he.search.pickOnMap}</option>}
          </select>
        </label>
        {renderDaysCheckboxes(
          add.daysOfWeek,
          (days) => setAdd({ ...add, daysOfWeek: days }),
        )}
        <label>
          {t.time}
          <input type="time" required value={add.time} onChange={(e) => setAdd({ ...add, time: e.target.value })} />
        </label>
        {renderOriginSelector(
          add.hasOrigin,
          add.originLabel,
          (v) => setAdd({ ...add, hasOrigin: v, originLabel: v ? add.originLabel : "" }),
          (v) => setAdd({ ...add, originLabel: v }),
        )}
        <div className="row">
          <label>
            {t.durationLabel}
            <input
              type="number"
              min="15"
              max="1440"
              step="15"
              value={add.durationMinutes}
              placeholder="-"
              onChange={(e) => setAdd({ ...add, durationMinutes: e.target.value })}
            />
          </label>
          <label>
            {t.budgetLabel}
            <input
              type="number"
              min="0"
              step="1"
              value={add.maxBudgetAgorot}
              placeholder="-"
              onChange={(e) => setAdd({ ...add, maxBudgetAgorot: e.target.value })}
            />
          </label>
        </div>
        <button type="submit" className="secondary" disabled={busy}>{t.add}</button>
      </form>
    </section>
  );
}
