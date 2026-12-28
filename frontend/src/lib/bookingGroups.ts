import type { Booking } from "../types";

/** One row in the bookings list: a single booking, or several grouped into one. */
export interface BookingRow {
  /** The booking shown: for a group, spans first start to last end with the summed total. */
  booking: Booking;
  /** All bookings in the row (one for a single booking). */
  members: Booking[];
  /** "3 ימים · 10/01–12/01" for a calendar range booking; null for a single booking. */
  groupLabel: string | null;
}

/** Formats a date as day/month in Israel time (e.g. 10/01). */
const dayMonth = new Intl.DateTimeFormat("he-IL", { timeZone: "Asia/Jerusalem", day: "2-digit", month: "2-digit" });
/** Extracts the hour of day in Israel time; used to tell night bookings from day bookings. */
const localHour = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Jerusalem", hour: "2-digit", hourCycle: "h23" });

/** Collapse bookings that share a booking_group_id into one row, keeping the list's order. */
export function groupBookings(bookings: Booking[]): BookingRow[] {
  const rows: BookingRow[] = [];
  const groups = new Map<string, Booking[]>();
  for (const booking of bookings) {
    const id = booking.booking_group_id;
    if (!id) {
      rows.push({ booking, members: [booking], groupLabel: null });
      continue;
    }
    if (!groups.has(id)) {
      groups.set(id, []);
      rows.push({ booking, members: groups.get(id)!, groupLabel: null });
    }
    groups.get(id)!.push(booking);
  }
  return rows.map((row) => {
    const id = row.booking.booking_group_id;
    if (!id) return row;
    const members = [...row.members].sort((a, b) => a.start_at.localeCompare(b.start_at));
    const first = members[0];
    const last = members[members.length - 1];
    const nights = Number(localHour.format(new Date(first.start_at))) >= 19;
    const unit = nights ? (members.length === 1 ? "לילה" : "לילות") : members.length === 1 ? "יום" : "ימים";
    const total = members.reduce((sum, b) => sum + Number(b.total), 0).toFixed(2);
    return {
      booking: { ...first, end_at: last.end_at, total },
      members,
      groupLabel: `${members.length} ${unit} · ${dayMonth.format(new Date(first.start_at))}–${dayMonth.format(new Date(last.start_at))}`,
    };
  });
}
