import { useEffect, useState } from "react";
import { errorMessage } from "../api/client";
import { routinesApi, savedLocationsApi } from "../api/services";
import { RoutinesPanel } from "../components/RoutinesPanel";
import { SavedLocationsPanel } from "../components/SavedLocationsPanel";
import { useAuth } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import type { Routine, SavedLocation } from "../types";

/** Page for the saved locations and the recurring routines (currently not linked: /routines redirects to the home page). */
export function RoutinesPage() {
  const { user } = useAuth();
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [savedLocations, setSavedLocations] = useState<SavedLocation[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    routinesApi
      .list()
      .then(setRoutines)
      .catch((err) => setLoadError(errorMessage(err)));
  }, []);

  useEffect(() => {
    if (!user) return;
    savedLocationsApi.list().then(setSavedLocations).catch(() => {});
  }, [user]);

  return (
    <div className="narrow wide stack">
      <h1>{he.routines.title}</h1>
      <SavedLocationsPanel />
      <RoutinesPanel
        routines={routines}
        onChange={setRoutines}
        picked={null}
        loadError={loadError}
        savedLocations={savedLocations}
      />
    </div>
  );
}
