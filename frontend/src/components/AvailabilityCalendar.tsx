import { he } from "../i18n/he";
import type { AvailabilityWindow } from "../types";

/** Props: the availability windows to draw. */
interface Props {
  windows: AvailabilityWindow[];
}

/** The seven days of the current week (Monday first) with their short Hebrew labels. */
function weekDays(): { label: string; date: Date }[] {
  const now = new Date();
  const monday = new Date(now);
  monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
  monday.setHours(0, 0, 0, 0);
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date(monday);
    d.setDate(monday.getDate() + i);
    return {
      label: he.routines.daysShort[d.getDay()],
      date: d,
    };
  });
}

/** The whole hours from `start` to `end`, inclusive. */
function hourRange(start: number, end: number): number[] {
  const hours: number[] = [];
  for (let h = start; h <= end; h++) hours.push(h);
  return hours;
}

/** Read-only week view (06:00-24:00) that draws each availability window as a priced block. */
export function AvailabilityCalendar({ windows }: Props) {
  const days = weekDays();
  const hours = hourRange(6, 23);

  /** Blocks (position, height and price label) for the windows that touch the given day. */
  function windowsForDay(day: Date): { top: number; height: number; label: string }[] {
    const dayStart = new Date(day);
    dayStart.setHours(0, 0, 0, 0);
    const dayEnd = new Date(day);
    dayEnd.setHours(23, 59, 59, 999);

    return windows
      .filter((w) => {
        const ws = new Date(w.start_at);
        const we = new Date(w.end_at);
        return ws <= dayEnd && we >= dayStart;
      })
      .map((w) => {
        const ws = new Date(w.start_at);
        const we = new Date(w.end_at);
        const startHour = Math.max(ws < dayStart ? 6 : ws.getHours() + ws.getMinutes() / 60, 6);
        const endHour = Math.min(we > dayEnd ? 24 : we.getHours() + we.getMinutes() / 60, 24);
        const top = ((startHour - 6) / (24 - 6)) * 100;
        const height = ((endHour - startHour) / (24 - 6)) * 100;
        return {
          top,
          height: Math.max(height, 2),
          label: `${he.common.shekel}${Number(w.price).toFixed(0)}`,
        };
      });
  }

  return (
    <div className="availability-calendar" role="img" aria-label={he.host.calendarLabel}>
      <div className="cal-hours">
        {hours.map((h) => (
          <div key={h} className="cal-hour-label">{String(h).padStart(2, "0")}:00</div>
        ))}
      </div>
      <div className="cal-grid">
        {days.map((day) => (
          <div key={day.label} className="cal-day">
            <div className="cal-day-label">{day.label}</div>
            <div className="cal-day-track">
              {windowsForDay(day.date).map((block, i) => (
                <div
                  key={i}
                  className="cal-block"
                  style={{ top: `${block.top}%`, height: `${block.height}%` }}
                  title={block.label}
                >
                  <span className="cal-block-label">{block.label}</span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
