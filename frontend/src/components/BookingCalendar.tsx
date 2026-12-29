import { useMemo, useState } from "react";
import { addIsoDays, selectableEnd } from "../lib/slotRange";
import type { CalendarDay, ListingCalendar, Slot } from "../types";

/** The selected date range; `end` stays null while the user is still choosing it. */
export interface DateRangeValue {
  start: string | null;
  end: string | null;
}

/** Props of the booking calendar. */
interface Props {
  calendar: ListingCalendar;
  slot: Slot;
  onSlotChange: (slot: Slot) => void;
  value: DateRangeValue;
  onChange: (value: DateRangeValue) => void;
  months: 1 | 2;
  /** YYYY-MM shown first; defaults to the calendar's first date. */
  initialMonth?: string;
}

/** Short Hebrew weekday names, Sunday first. */
const WEEKDAYS = ["א׳", "ב׳", "ג׳", "ד׳", "ה׳", "ו׳", "ש׳"];
/** Formatter for the month title (month name and year). */
const monthTitle = new Intl.DateTimeFormat("he-IL", { month: "long", year: "numeric", timeZone: "UTC" });

/** Returns the month (YYYY-MM) `delta` months after `month`. */
function shiftMonth(month: string, delta: number): string {
  const date = new Date(`${month}-01T12:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + delta);
  return date.toISOString().slice(0, 7);
}

/** The dates of a month in calendar order, with null padding before the first weekday. */
function monthCells(month: string): (string | null)[] {
  const first = `${month}-01`;
  const lead = new Date(`${first}T12:00:00Z`).getUTCDay();
  const cells: (string | null)[] = Array.from({ length: lead }, () => null);
  for (let date = first; date.startsWith(month); date = addIsoDays(date, 1)) cells.push(date);
  return cells;
}

/** Airbnb-style day/night range picker. Booked dates are blue, closed are grey; neither is selectable. */
export function BookingCalendar({ calendar, slot, onSlotChange, value, onChange, months, initialMonth }: Props) {
  const byDate = useMemo(() => new Map<string, CalendarDay>(calendar.days.map((d) => [d.date, d])), [calendar.days]);
  const firstMonth = calendar.days[0]?.date.slice(0, 7) ?? new Date().toISOString().slice(0, 7);
  const lastMonth = calendar.days.at(-1)?.date.slice(0, 7) ?? firstMonth;
  const [month, setMonth] = useState(initialMonth ?? firstMonth);
  const shown = Array.from({ length: months }, (_, i) => shiftMonth(month, i));
  const choosingEnd = value.start !== null && value.end === null;

  /** Availability of a date for the chosen slot; dates missing from the calendar count as closed. */
  function stateOf(date: string) {
    return byDate.get(date)?.[slot] ?? "closed";
  }

  /** True when the date cannot be picked: not free, or beyond the first blocked date after the start. */
  function isDisabled(date: string): boolean {
    if (stateOf(date) !== "free") return true;
    if (!choosingEnd || value.start === null) return false;
    // Before the start: allowed, it restarts the selection. After: only up to the first unavailable date.
    return date > value.start && !selectableEnd(calendar.days, slot, value.start, date);
  }

  /** Handles a click: the first click (or an earlier date) sets the start, the next sets the end. */
  function pick(date: string) {
    if (isDisabled(date)) return;
    if (!choosingEnd || value.start === null || date < value.start) onChange({ start: date, end: null });
    else onChange({ start: value.start, end: date });
  }

  /** True when the date lies inside the selected range. */
  function inRange(date: string): boolean {
    return value.start !== null && value.end !== null && date >= value.start && date <= value.end;
  }

  return (
    <section className="booking-calendar" aria-label="יומן הזמנות">
      <div className="slot-toggle" role="group" aria-label="סוג הזמנה">
        {([["day", "☀ יום", "07:00–19:00"], ["night", "☾ לילה", "19:00–07:00"]] as const).map(([id, label, hours]) => (
          <button key={id} type="button" className={slot === id ? "selected" : "secondary"} aria-pressed={slot === id} onClick={() => onSlotChange(id)}>
            {label} <small>{hours}</small>
          </button>
        ))}
      </div>
      <div className="booking-calendar-nav">
        <button type="button" className="icon-btn" aria-label="חודש קודם" disabled={month <= firstMonth} onClick={() => setMonth(shiftMonth(month, -1))}>›</button>
        <button type="button" className="icon-btn" aria-label="חודש הבא" disabled={shiftMonth(month, months - 1) >= lastMonth} onClick={() => setMonth(shiftMonth(month, 1))}>‹</button>
      </div>
      <div className="booking-calendar-months">
        {shown.map((m) => (
          <div className="booking-month" key={m}>
            <h3>{monthTitle.format(new Date(`${m}-01T12:00:00Z`))}</h3>
            <div className="booking-month-grid" role="grid">
              {WEEKDAYS.map((w) => <span key={w} className="weekday" aria-hidden="true">{w}</span>)}
              {monthCells(m).map((date, i) => {
                if (date === null) return <span key={`pad-${i}`} />;
                const state = stateOf(date);
                const disabled = isDisabled(date);
                const classes = [
                  "booking-day",
                  state === "booked" ? "is-booked" : "",
                  state === "closed" ? "is-closed" : "",
                  disabled && state === "free" ? "is-unreachable" : "",
                  date === value.start || date === value.end ? "is-edge" : "",
                  inRange(date) ? "is-in-range" : "",
                ].filter(Boolean).join(" ");
                return (
                  <button
                    key={date}
                    type="button"
                    role="gridcell"
                    data-testid={`cal-${date}`}
                    className={classes}
                    aria-disabled={disabled ? "true" : "false"}
                    aria-selected={inRange(date) || date === value.start}
                    title={state === "booked" ? "תפוס" : state === "closed" ? "סגור" : undefined}
                    aria-label={`${date}${state === "booked" ? ", תפוס" : state === "closed" ? ", סגור" : ""}`}
                    onClick={() => pick(date)}
                  >
                    {Number(date.slice(-2))}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      <ul className="booking-calendar-legend" aria-label="מקרא">
        <li><i className="swatch free" />פנוי</li>
        <li><i className="swatch booked" />תפוס</li>
        <li><i className="swatch closed" />סגור</li>
      </ul>
    </section>
  );
}
