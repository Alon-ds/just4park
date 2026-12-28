import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { errorMessage } from "../api/client";
import { marketplaceApi } from "../api/services";
import { BookingItem } from "../components/BookingItem";
import { he } from "../i18n/he";
import type { Booking, Listing, ListingImage } from "../types";
import { listingCover } from "../lib/listingMedia";
import { groupBookings } from "../lib/bookingGroups";

/** Which bookings to list. */
type BookingFilter = "all" | "active" | "past" | "cancelled";

/** Statuses of bookings that are still live. */
const ACTIVE_STATUSES = new Set(["confirmed", "held", "quoted", "in_use", "pending"]);
/** Statuses of bookings that ended without happening. */
const TERMINAL_CANCELLED = new Set(["cancelled", "declined", "expired"]);

/** The bookings that match the filter (active, past, cancelled or all). */
function filterBookings(bookings: Booking[], filter: BookingFilter): Booking[] {
  switch (filter) {
    case "active":
      return bookings.filter((b) => ACTIVE_STATUSES.has(b.status));
    case "past":
      return bookings.filter((b) => b.status === "completed");
    case "cancelled":
      return bookings.filter((b) => TERMINAL_CANCELLED.has(b.status));
    default:
      return bookings;
  }
}

/** Hebrew label of each filter. */
const FILTER_LABELS: Record<BookingFilter, string> = {
  all: he.bookings.all,
  active: he.bookings.active,
  past: he.bookings.past,
  cancelled: he.bookings.cancelled,
};

/** The driver's bookings: filters, grouped range bookings with listing photos, navigation and cancel (with confirmation). */
export function MyBookingsPage() {
  const [bookings, setBookings] = useState<Booking[] | null>(null);
  const [listingMedia, setListingMedia] = useState<Record<string, { listing: Listing; images: ListingImage[] }>>({});
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [confirmCancelId, setConfirmCancelId] = useState<string | null>(null);
  const [filter, setFilter] = useState<BookingFilter>("all");

  /** Loads the bookings, then each booking's listing and images for the cards. */
  const load = useCallback(async () => {
    try {
      const rows = await marketplaceApi.myBookings();
      setBookings(rows);
      const ids = [...new Set(rows.map((booking) => booking.listing_id))];
      const entries = await Promise.all(ids.map(async (id) => {
        try {
          const listing = await marketplaceApi.getListing(id);
          const images = await marketplaceApi.listingImages(id).catch(() => []);
          return [id, { listing, images }] as const;
        } catch {
          return null;
        }
      }));
      setListingMedia(Object.fromEntries(entries.filter((entry): entry is NonNullable<typeof entry> => entry !== null)));
      setError(null);
    } catch (e) {
      setError(`${he.bookings.loadFailed} ${errorMessage(e)}`);
      setBookings((b) => b ?? []);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(
    () => (bookings ? groupBookings(filterBookings(bookings, filter)) : null),
    [bookings, filter],
  );

  function requestCancel(b: Booking) {
    setConfirmCancelId(b.id);
  }

  async function doCancel(b: Booking, members: Booking[]) {
    setConfirmCancelId(null);
    setBusyId(b.id);
    setError(null);
    try {
      for (const member of members) {
        const updated = await marketplaceApi.cancelBooking(member.id);
        setBookings((list) => (list ?? []).map((x) => (x.id === updated.id ? updated : x)));
      }
    } catch (e) {
      setError(`${he.bookings.cancelFailed} ${errorMessage(e)}`);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="stack">
      <h1>{he.bookings.title}</h1>
      <nav className="tabs" role="tablist" aria-label={he.bookings.title}>
        {(Object.keys(FILTER_LABELS) as BookingFilter[]).map((f) => (
          <button
            key={f}
            type="button"
            role="tab"
            aria-selected={filter === f}
            className={filter === f ? "tab active" : "tab"}
            onClick={() => setFilter(f)}
          >
            {FILTER_LABELS[f]}
          </button>
        ))}
      </nav>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {filtered === null && <p className="muted">{he.common.loading}</p>}
      {filtered !== null && filtered.length === 0 && !error && (
        <p className="muted">
          {he.bookings.none} <Link to="/">{he.bookings.search}</Link>
        </p>
      )}
      <div className="cards">
        {(filtered ?? []).map(({ booking: b, members, groupLabel }) => (
          <div key={b.id}>
            <BookingItem booking={b} testId="booking-item" onCancel={requestCancel} busy={busyId === b.id} listing={listingMedia[b.listing_id]?.listing} cover={listingCover(listingMedia[b.listing_id]?.images ?? [])} groupLabel={groupLabel} />
            {confirmCancelId === b.id && (
              <div className="warning row" role="alertdialog" aria-label={he.bookings.cancelConfirm} style={{ marginTop: "0.5rem" }}>
                <span>{he.bookings.cancelConfirm}</span>
                <button type="button" className="danger" disabled={busyId === b.id} onClick={() => void doCancel(b, members)}>
                  {he.common.yes}
                </button>
                <button type="button" className="secondary" onClick={() => setConfirmCancelId(null)}>
                  {he.common.no}
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
