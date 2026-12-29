import { he } from "../i18n/he";
import { formatDateTime } from "../lib/time";
import { navigateUrl } from "../lib/places";
import type { Booking, Listing, ListingImage } from "../types";
import { ListingCover } from "./ListingCover";

/** Props of a booking card. */
interface Props {
  booking: Booking;
  /** Test id for the card element. */
  testId: string;
  /** Present for the driver's own list: shows navigate and (when confirmed) cancel. */
  onCancel?: (b: Booking) => void;
  /** True while a cancel is in progress; disables the button. */
  busy?: boolean;
  /** The booked listing, to show its cover image. */
  listing?: Listing;
  /** The listing's cover image. */
  cover?: ListingImage;
  /** Calendar range bookings: replaces the date-time heading, e.g. "3 ימים · 10/01–12/01". */
  groupLabel?: string | null;
}

/** Card for one booking: dates, status badge, total, and (for drivers) navigate and cancel buttons. */
export function BookingItem({ booking, testId, onCancel, busy, listing, cover, groupLabel }: Props) {
  return (
    <article className="card" data-testid={testId}>
      {listing && <><ListingCover image={cover} metadata={listing.listing_metadata} fallbackUrl={listing.listing_metadata?.gallery_image_urls?.[0] ?? listing.listing_metadata?.image_url} title={listing.listing_metadata?.title ?? "חניה"} requiresAuth={listing.state !== "active"} className="booking-cover"/><h4 className="booking-listing-title">{listing.listing_metadata?.title ?? "חניה"}</h4></>}
      <header className="card-head">
        <h3>
          {groupLabel ?? `${formatDateTime(booking.start_at)} - ${formatDateTime(booking.end_at)}`}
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
