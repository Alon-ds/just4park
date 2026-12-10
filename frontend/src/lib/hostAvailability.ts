import type { AvailabilityWindow, AvailabilityWindowCreate, PackageType } from "../types";
import { localInputToUtcIso } from "./time";

type WindowLike = Omit<Pick<AvailabilityWindow, "start_at" | "end_at" | "package_type" | "price">, "price"> & { price: string | number };

function overlap(aStart: number, aEnd: number, bStart: number, bEnd: number): boolean {
  return aStart < bEnd && aEnd > bStart;
}

function asCreate(window: WindowLike, start_at = window.start_at, end_at = window.end_at): AvailabilityWindowCreate {
  return { start_at, end_at, package_type: window.package_type, price: Number(window.price) };
}

export function removeAvailabilityRange(
  windows: WindowLike[], startAt: string, endAt: string,
): AvailabilityWindowCreate[] {
  const blockStart = new Date(startAt).getTime();
  const blockEnd = new Date(endAt).getTime();
  if (!Number.isFinite(blockStart) || !Number.isFinite(blockEnd) || blockEnd <= blockStart) throw new Error("טווח החסימה אינו תקין");
  return windows.flatMap((window) => {
    const start = new Date(window.start_at).getTime();
    const end = new Date(window.end_at).getTime();
    if (!overlap(start, end, blockStart, blockEnd)) return [asCreate(window)];
    const kept: AvailabilityWindowCreate[] = [];
    if (start < blockStart) kept.push(asCreate(window, window.start_at, new Date(blockStart).toISOString()));
    if (blockEnd < end) kept.push(asCreate(window, new Date(blockEnd).toISOString(), window.end_at));
    return kept;
  });
}

export function addAvailabilityWindow(
  windows: WindowLike[], added: AvailabilityWindowCreate,
): AvailabilityWindowCreate[] {
  const kept = windows.flatMap((window) => {
    if (window.package_type !== added.package_type) return [asCreate(window)];
    const start = new Date(window.start_at).getTime();
    const end = new Date(window.end_at).getTime();
    const newStart = new Date(added.start_at).getTime();
    const newEnd = new Date(added.end_at).getTime();
    if (!overlap(start, end, newStart, newEnd)) return [asCreate(window)];
    const pieces: AvailabilityWindowCreate[] = [];
    if (start < newStart) pieces.push(asCreate(window, window.start_at, new Date(newStart).toISOString()));
    if (newEnd < end) pieces.push(asCreate(window, new Date(newEnd).toISOString(), window.end_at));
    return pieces;
  });
  kept.push(added);
  return kept.sort((a, b) => a.start_at.localeCompare(b.start_at) || a.package_type.localeCompare(b.package_type));
}

export function generateWeeklyWindows(
  firstDate: string,
  weekdays: number[],
  startTime: string,
  endTime: string,
  package_type: PackageType,
  price: number,
  horizonDays = 60,
): AvailabilityWindowCreate[] {
  const allowed = new Set(weekdays);
  const startDate = new Date(`${firstDate}T12:00:00Z`);
  const result: AvailabilityWindowCreate[] = [];
  for (let offset = 0; offset < horizonDays; offset++) {
    const day = new Date(startDate);
    day.setUTCDate(day.getUTCDate() + offset);
    if (!allowed.has(day.getUTCDay())) continue;
    const date = day.toISOString().slice(0, 10);
    const start = localInputToUtcIso(`${date}T${startTime}`);
    const endDate = endTime <= startTime
      ? new Date(day.getTime() + 24 * 60 * 60_000).toISOString().slice(0, 10)
      : date;
    const end = localInputToUtcIso(`${endDate}T${endTime}`);
    result.push({ start_at: start, end_at: end, package_type, price });
  }
  return result;
}
