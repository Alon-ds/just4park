import type { Booking } from "../types";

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

export function bookingCreatedAtLabel(
  booking: BookingActivity,
  formatDateTime: (value: string) => string,
): string {
  return booking.created_at == null
    ? "מועד היצירה לא ידוע"
    : formatDateTime(booking.created_at);
}
