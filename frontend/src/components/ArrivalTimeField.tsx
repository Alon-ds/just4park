import { useId, type ReactNode } from "react";
import type { NavigationStatus } from "../lib/navigation-state";
import { he } from "../i18n/he";
import { toLocalInput } from "../lib/time";
import { arrivalFromTime, departureFromTime, isNextDay, toTimeValue } from "../lib/timeOfDay";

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
  /** Control shown inside the arrival tile, such as "calculate arrival". */
  arrivalAction?: ReactNode;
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
  arrivalAction,
}: ArrivalTimeFieldProps) {
  // Parking duration is a pricing input, not a search filter. It is edited in
  // the parking details surface after results are available.
  void durationMinutes;
  void onDurationChange;
  void exitTimeFixed;
  void exitAt;
  void onExitChange;
  void onExitTimeModeChange;
  const id = useId();
  const drivingMins = etaSeconds != null ? Math.ceil(etaSeconds / 60) : null;
  const withTraffic = etaSource === "amazon_location_routes_v2" || etaSource === "amazon_location_routes";
  // Until a route is known the arrival is only a copy of the departure, so it is not called "calculated".
  const placeholderArrival = !arrivalIsManual && drivingMins === null && arrivalAt === departureAt;

  const leavesTomorrow = isNextDay(departureAt, toLocalInput(new Date()));
  const departureTag = leavesTomorrow ? he.arrivalTime.tomorrow : null;
  const arrivalTag = isNextDay(arrivalAt, departureAt)
    ? leavesTomorrow ? he.arrivalTime.dayAfter : he.arrivalTime.tomorrow
    : departureTag;

  return (
    <div className="arrival-time-field">
      <div className="time-tile">
        <div className="time-tile-head">
          <label htmlFor={`${id}-departure`}>{he.arrivalTime.departure}</label>
          {departureTag && <span className="day-tag" id={`${id}-departure-day`}>{departureTag}</span>}
        </div>
        <input
          id={`${id}-departure`}
          type="time"
          dir="ltr"
          required
          value={toTimeValue(departureAt)}
          aria-describedby={departureTag ? `${id}-departure-day` : undefined}
          // A half-edited time is reported as empty; the last full departure stays in force.
          onChange={(e) => { if (e.target.value) onDepartureChange(departureFromTime(e.target.value, new Date())); }}
        />
        {onDepartNow && (
          <button type="button" className="now-chip" aria-pressed={departNow === true} onClick={onDepartNow}>
            {he.arrivalTime.departNow}
          </button>
        )}
      </div>

      <div className={`time-tile${placeholderArrival ? " is-placeholder" : ""}`}>
        <div className="time-tile-head">
          <label htmlFor={`${id}-arrival`}>{he.arrivalTime.arrival}</label>
          {arrivalTag && <span className="day-tag" id={`${id}-arrival-day`}>{arrivalTag}</span>}
        </div>
        <input
          id={`${id}-arrival`}
          type="time"
          dir="ltr"
          value={toTimeValue(arrivalAt)}
          aria-describedby={`${arrivalTag ? `${id}-arrival-day ` : ""}${id}-arrival-note`}
          onChange={(e) => onArrivalChange(arrivalFromTime(e.target.value, departureAt), true)}
        />
        <div className="time-note" id={`${id}-arrival-note`}>
          {arrivalIsManual ? (
            <>
              <span className="sr-only" data-testid="arrival-manual-hint">{he.arrivalTime.manualOverride}</span>
              <button type="button" className="restore-auto" onClick={() => onArrivalChange(arrivalAt, false)}>
                {he.arrivalTime.restoreAuto}
              </button>
            </>
          ) : navStatus === "calculating" ? (
            <span data-testid="arrival-hint">{he.arrivalTime.calculating}</span>
          ) : placeholderArrival ? (
            <span data-testid="arrival-hint">{he.arrivalTime.notCalculated}</span>
          ) : (
            <span data-testid="arrival-hint">
              {he.arrivalTime.autoHint}
              {/* The routing provider decides the traffic wording but is never named. */}
              {drivingMins !== null && (
                <>
                  {" · "}
                  <span data-testid="driving-duration">
                    {withTraffic ? he.arrivalTime.trafficDrivingDuration(drivingMins) : he.arrivalTime.drivingDuration(drivingMins)}
                  </span>
                </>
              )}
            </span>
          )}
        </div>
        {arrivalAction}
      </div>
      {/* Exit time and duration remain internal pricing inputs. They are edited
          only inside parking pricing details after results are available. */}
    </div>
  );
}
