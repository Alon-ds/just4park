import { useEffect, useRef, useState } from "react";
import { he } from "../i18n/he";

interface Props {
  /** Locates the driver and searches again. Resolves to a message when it could not, otherwise null. */
  onUseLocation: () => Promise<string | null>;
  onUseDeparture: () => void;
  disabled?: boolean;
}

/** Private parking is booked for a time window, so it needs an arrival time. This card gets one in a single tap. */
export function PrivateParkingCard({ onUseLocation, onUseDeparture, disabled = false }: Props) {
  const [locating, setLocating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  async function locate() {
    setLocating(true);
    setError(null);
    const message = await onUseLocation();
    if (!mounted.current) return;
    setLocating(false);
    setError(message);
  }

  return (
    <section className="private-prompt" aria-labelledby="private-prompt-title">
      <svg className="private-prompt-icon" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M3.5 11 12 4l8.5 7M6 9.5V20h12V9.5" />
        <path d="M10.5 17v-6h2.2a1.9 1.9 0 0 1 0 3.8h-2.2" />
      </svg>
      <div className="private-prompt-text">
        <h2 id="private-prompt-title">{he.search.listingsHeading}</h2>
        <p>{he.search.arrivalUnconfirmed}</p>
      </div>
      <div className="private-prompt-actions">
        <button type="button" onClick={() => void locate()} disabled={disabled || locating} aria-busy={locating}>
          {locating ? he.origin.locating : he.search.useMyLocation}
        </button>
        <button type="button" className="secondary" onClick={onUseDeparture} disabled={disabled}>
          {he.search.useDepartureAsArrival}
        </button>
      </div>
      {error && <p className="error private-prompt-error" role="alert">{error}</p>}
    </section>
  );
}
