import { he } from "../i18n/he";
import { formatDateTime } from "../lib/time";
import { navigateUrl } from "../lib/places";
import type { Booking } from "../types";

interface Props {
  booking: Booking;
  testId: string;
  /** Present for the driver's own list: shows navigate and (when confirmed) cancel. */
  onCancel?: (b: Booking) => void;
  busy?: boolean;
}

export function BookingItem({ booking, testId, onCancel, busy }: Props) {
  return (
    <article className="card" data-testid={testId}>
      <header className="card-head">
        <h3>
          {formatDateTime(booking.start_at)} - {formatDateTime(booking.end_at)}
        </h3>
        <span className={`badge ${
          booking.status === "confirmed" || booking.status === "in_use" ? "status-AVAILABLE" :
          booking.status === "cancelled" || booking.status === "declined" || booking.status === "expired" ? "status-FULL" :
          booking.status === "completed" ? "status-LIMITED" :
          booking.status === "pending" ? "status-UNKNOWN" :
          "status-UNKNOWN"
        }`}>
          {he.booking.statusValues[booking.status] ?? booking.status}
        </span>
      </header>
      <p>
        {he.booking.total}: {he.common.shekel}
        {Number(booking.total).toFixed(2)}
      </p>
      {onCancel && (
        <div className="booking-actions">
          <a className="btn secondary" href={navigateUrl(booking.nav_lat, booking.nav_lon)} target="_blank" rel="noreferrer">
            {he.bookings.navigate}
          </a>
          {(booking.status === "confirmed" || booking.status === "pending") && (
            <button type="button" className="danger" disabled={busy} onClick={() => onCancel(booking)}>
              {he.bookings.cancel}
            </button>
          )}
        </div>
      )}
    </article>
  );
}
