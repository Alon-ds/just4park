import type { Booking } from "../types";

/** The two booking fields needed to order bookings by activity. */
type BookingActivity = Pick<Booking, "id" | "created_at">;

/** Keep unknown historical creation times last in both inbox orderings. */
export function compareBookingActivity(
  left: BookingActivity,
  right: BookingActivity,
  newestFirst: boolean,
): number {
  if (left.created_at == null || right.created_at == null) {
    if (left.created_at == null && right.created_at == null) {
      return left.id.localeCompare(right.id);
    }
    return left.created_at == null ? 1 : -1;
  }

  const byTimestamp = left.created_at.localeCompare(right.created_at);
  if (byTimestamp !== 0) return newestFirst ? -byTimestamp : byTimestamp;
  return left.id.localeCompare(right.id);
}

/** Hebrew label for when a booking was created, or "unknown" for old bookings without a date. */
export function bookingCreatedAtLabel(
  booking: BookingActivity,
  formatDateTime: (value: string) => string,
): string {
  return booking.created_at == null
    ? "מועד היצירה לא ידוע"
    : formatDateTime(booking.created_at);
}
