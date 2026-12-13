import type { NavigationStatus } from "../lib/navigation-state";
import { he } from "../i18n/he";

export interface ArrivalTimeFieldProps {
  departureAt: string;
  departNow?: boolean;
  onDepartNow?: () => void;
  arrivalAt: string;
  arrivalIsManual: boolean;
  exitTimeFixed: boolean;
  exitAt: string;
  durationMinutes: number;
  onDepartureChange: (v: string) => void;
  onArrivalChange: (v: string, isManual: boolean) => void;
  onExitChange: (v: string) => void;
  onDurationChange: (minutes: number) => void;
  onExitTimeModeChange: (fixed: boolean) => void;
  etaSeconds?: number | null;
  etaSource?: string;
  navStatus?: NavigationStatus;
}

export function ArrivalTimeField({
  departureAt,
  departNow,
  onDepartNow,
  arrivalAt,
  arrivalIsManual,
  exitTimeFixed,
  exitAt,
  durationMinutes,
  onDepartureChange,
  onArrivalChange,
  onExitChange,
  onDurationChange,
  onExitTimeModeChange,
  etaSeconds,
  etaSource,
  navStatus,
}: ArrivalTimeFieldProps) {
  // Parking duration is a pricing input, not a search filter. It is edited in
  // the parking details surface after results are available.
  void durationMinutes;
  void onDurationChange;
  void exitTimeFixed;
  void exitAt;
  void onExitChange;
  void onExitTimeModeChange;
  const drivingMins = etaSeconds != null ? Math.ceil(etaSeconds / 60) : null;
  const sourceLabel = etaSource === "amazon_location_routes_v2" || etaSource === "amazon_location_routes"
    ? he.arrivalTime.sourceAmazon
    : etaSource === "mock" ? he.arrivalTime.sourceMock : null;
  return (
    <div className="arrival-time-field">
      <label>
        <span>{he.arrivalTime.departure}</span>
        <input
          type="datetime-local"
          value={departureAt}
          onChange={(e) => onDepartureChange(e.target.value)}
        />
      </label>
      {onDepartNow && (departNow ? (
        <small>{he.arrivalTime.departNow}</small>
      ) : (
        <button type="button" onClick={onDepartNow}>{he.arrivalTime.departNow}</button>
      ))}

      <label>
        <span>{he.arrivalTime.arrival}</span>
        <input
          type="datetime-local"
          value={arrivalAt}
          onChange={(e) => onArrivalChange(e.target.value, true)}
        />
      </label>
      {arrivalIsManual ? (
        <div className="arrival-time-field__manual">
          <span data-testid="arrival-manual-hint">{he.arrivalTime.manualOverride}</span>{" "}
          <button type="button" onClick={() => onArrivalChange(arrivalAt, false)}>
            {he.arrivalTime.restoreAuto}
          </button>
        </div>
      ) : navStatus === "calculating" ? (
        <span data-testid="arrival-hint">{he.arrivalTime.calculating}</span>
      ) : (
        <div data-testid="arrival-hint">
          <span>{he.arrivalTime.autoHint}</span>
          {drivingMins != null && (
            <span data-testid="driving-duration" style={{ marginInlineStart: "0.5rem" }}>
              {sourceLabel === he.arrivalTime.sourceAmazon
                ? he.arrivalTime.trafficDrivingDuration(drivingMins)
                : he.arrivalTime.drivingDuration(drivingMins)}
            </span>
          )}
          {sourceLabel && (
            <span data-testid="eta-source" style={{ marginInlineStart: "0.5rem", opacity: 0.7, fontSize: "0.85em" }}>
              {sourceLabel}
            </span>
          )}
        </div>
      )}

      {/* Exit time and duration remain internal pricing inputs. They are edited
          only inside parking pricing details after results are available. */}
    </div>
  );
}
