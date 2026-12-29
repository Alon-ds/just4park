import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../auth/AuthProvider";
import { savedLocationsApi } from "../api/services";
import { errorMessage } from "../api/client";
import { he } from "../i18n/he";
import { AddressInput } from "./AddressInput";
import {
  deleteSavedLocation as lsDelete,
  listSavedLocations as lsList,
} from "../lib/savedLocations";
import type { SavedLocation } from "../types";

/** Hebrew texts of the saved-locations panel. */
const t = he.savedLocations;

/** The form state while adding or editing a saved location. */
interface EditState {
  id: string | null; // null = creating new
  slot: "home" | "work" | null;
  name: string;
  address: string;
  lat: number | null;
  lon: number | null;
}

/** An empty form for a new location, optionally for the home or work slot. */
function emptyEdit(slot: "home" | "work" | null): EditState {
  return { id: null, slot, name: "", address: "", lat: null, lon: null };
}

/** Props of the saved-locations panel. */
interface Props {
  /** A point picked on the map that the user can use as the address. */
  mapPinOffer?: { lat: number; lon: number } | null;
  /** Called after the map point was used. */
  onMapPinAccepted?: () => void;
  /** Called after the saved locations changed on the server. */
  onChange?: () => void;
}

/** Panel to manage saved places (home, work, others) on the server, with a one-time move of places saved earlier in this browser. */
export function SavedLocationsPanel({ mapPinOffer, onMapPinAccepted, onChange }: Props) {
  const { user } = useAuth();
  const [locations, setLocations] = useState<SavedLocation[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<EditState | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [migrationItems, setMigrationItems] = useState<ReturnType<typeof lsList>>([]);
  const [migrating, setMigrating] = useState(false);

  /** Loads the saved locations from the server. */
  const reload = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError(null);
    try {
      setLocations(await savedLocationsApi.list());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    void reload();
  }, [reload]);

  // Detect localStorage locations that haven't been migrated
  useEffect(() => {
    if (!user) return;
    const local = lsList();
    if (local.length > 0) setMigrationItems(local);
  }, [user]);

  /** Uploads the places saved locally in this browser to the server, removing each local copy. */
  async function migrateLocalStorage() {
    setMigrating(true);
    setError(null);
    try {
      for (const loc of migrationItems) {
        await savedLocationsApi.create({
          slot: loc.key === "home" || loc.key === "work" ? loc.key : null,
          name: loc.name,
          address: loc.address,
          lat: loc.lat,
          lon: loc.lon,
        });
        lsDelete(loc.key);
      }
      setMigrationItems([]);
      await reload();
      onChange?.();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setMigrating(false);
    }
  }

  /** Discards the local places instead of moving them. */
  function dismissMigration() {
    for (const loc of migrationItems) lsDelete(loc.key);
    setMigrationItems([]);
  }

  /** Fills the form's address and coordinates from the point picked on the map. */
  function acceptMapPin() {
    if (!editing || !mapPinOffer) return;
    setEditing({
      ...editing,
      address: `${mapPinOffer.lat.toFixed(5)}, ${mapPinOffer.lon.toFixed(5)}`,
      lat: mapPinOffer.lat,
      lon: mapPinOffer.lon,
    });
    onMapPinAccepted?.();
  }

  /** Creates or updates the location from the form, then reloads. */
  async function saveEdit() {
    if (!editing || editing.lat === null || editing.lon === null) return;
    setError(null);
    try {
      const payload = {
        slot: editing.slot,
        name: editing.name.trim() || editing.address,
        address: editing.address,
        lat: editing.lat,
        lon: editing.lon,
      };
      if (editing.id) {
        await savedLocationsApi.update(editing.id, payload);
      } else {
        await savedLocationsApi.create(payload);
      }
      setEditing(null);
      await reload();
      onChange?.();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  /** Deletes the location after the user confirmed, then reloads. */
  async function confirmAndDelete(id: string) {
    setConfirmDeleteId(null);
    setError(null);
    try {
      await savedLocationsApi.remove(id);
      await reload();
      onChange?.();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (!user) return null;

  const hasHome = locations.some((l) => l.slot === "home");
  const hasWork = locations.some((l) => l.slot === "work");

  return (
    <section className="card stack" aria-labelledby="saved-locations-heading">
      <h2 id="saved-locations-heading">{t.title}</h2>

      {migrationItems.length > 0 && (
        <div className="card stack" role="alert">
          <p className="small">{t.migratePrompt(migrationItems.length)}</p>
          <div className="booking-actions">
            <button type="button" onClick={() => void migrateLocalStorage()} disabled={migrating}>
              {t.migrateConfirm}
            </button>
            <button type="button" className="secondary" onClick={dismissMigration}>
              {t.migrateDismiss}
            </button>
          </div>
        </div>
      )}

      {loading && <p className="muted small">{t.loading}</p>}

      <ul className="plain" aria-label={t.title}>
        {locations.map((loc) => (
          <li key={loc.id} className="routine-row" data-testid={`saved-location-${loc.slot ?? loc.id}`}>
            <span>
              <strong>{loc.name}</strong>
              {loc.address && loc.address !== loc.name && (
                <span className="muted small"> · {loc.address}</span>
              )}
            </span>
            <div className="booking-actions">
              <button
                type="button"
                className="link"
                onClick={() =>
                  setEditing({
                    id: loc.id,
                    slot: loc.slot,
                    name: loc.name,
                    address: loc.address,
                    lat: loc.lat,
                    lon: loc.lon,
                  })
                }
              >
                {t.editAddress}
              </button>
              {confirmDeleteId === loc.id ? (
                <>
                  <button
                    type="button"
                    className="danger"
                    onClick={() => void confirmAndDelete(loc.id)}
                  >
                    {t.confirmDelete}
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => setConfirmDeleteId(null)}
                  >
                    {t.cancel}
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  className="link"
                  onClick={() => setConfirmDeleteId(loc.id)}
                >
                  {t.deletePlace}
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>

      <div className="booking-actions">
        {!hasHome && (
          <button
            type="button"
            className="secondary"
            onClick={() => setEditing({ ...emptyEdit("home"), name: t.home })}
          >
            + {t.home}
          </button>
        )}
        {!hasWork && (
          <button
            type="button"
            className="secondary"
            onClick={() => setEditing({ ...emptyEdit("work"), name: t.work })}
          >
            + {t.work}
          </button>
        )}
        <button type="button" className="secondary" onClick={() => setEditing(emptyEdit(null))}>
          {t.addPlace}
        </button>
      </div>

      {editing && (
        <div className="card stack" role="form" aria-label={t.editAddress}>
          <h3>
            {editing.slot === "home"
              ? t.home
              : editing.slot === "work"
                ? t.work
                : editing.id
                  ? t.editAddress
                  : t.addPlace}
          </h3>
          <label>
            {t.nameLabel}
            <input
              value={editing.name}
              onChange={(e) => setEditing({ ...editing, name: e.target.value })}
            />
          </label>
          <label>
            {t.addressLabel}
            <AddressInput
              value={editing.address}
              ariaLabel={t.addressLabel}
              placeholder={t.addressLabel}
              onChange={(address, coords) => setEditing({
                ...editing,
                address,
                lat: coords?.lat ?? null,
                lon: coords?.lon ?? null,
              })}
            />
          </label>
          {mapPinOffer && (
            <button type="button" className="secondary" onClick={acceptMapPin}>
              {t.setFromMap}
            </button>
          )}
          {editing.lat === null && editing.address.length > 0 && (
            <p className="error-inline">{he.search.chooseSuggestedDestination}</p>
          )}
          <div className="booking-actions">
            <button
              type="button"
              disabled={editing.lat === null || !editing.address}
              onClick={() => void saveEdit()}
            >
              {t.saveChanges}
            </button>
            <button type="button" className="secondary" onClick={() => setEditing(null)}>
              {t.cancel}
            </button>
          </div>
        </div>
      )}

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
