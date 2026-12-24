import { voiceHe } from "../lib/voice";
import type { PlacePoint } from "../lib/voiceResolution";

/** "Not this one?" with the other places of the same name. One tap uses the other place instead. */
export function OtherPlaces({ places, onPick, disabled }: { places: PlacePoint[]; onPick: (place: PlacePoint) => void; disabled?: boolean }) {
  if (places.length === 0) return null;
  return (
    <div className="other-places" role="group" aria-label={voiceHe.notThis}>
      <span>{voiceHe.notThis}</span>
      {places.map((place) => (
        <button key={`${place.name}-${place.lat}-${place.lon}`} type="button" disabled={disabled} onClick={() => onPick(place)}>
          {place.name}
        </button>
      ))}
    </div>
  );
}
