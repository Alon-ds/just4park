import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CalendarDay, ListingCalendar } from "../types";
import { BookingCalendar } from "./BookingCalendar";

function day(date: string, dayState: CalendarDay["day"], night: CalendarDay["night"]): CalendarDay {
  return { date, day: dayState, night, day_price: dayState === "free" ? "40" : null, night_price: night === "free" ? "25" : null };
}

const calendar: ListingCalendar = {
  listing_id: "l1",
  monthly_price: null,
  days: [
    day("2027-01-10", "free", "booked"),
    day("2027-01-11", "booked", "free"),
    day("2027-01-12", "free", "free"),
    day("2027-01-13", "closed", "free"),
  ],
};

function cell(date: string) {
  return screen.getByTestId(`cal-${date}`);
}

describe("BookingCalendar", () => {
  it("shows booked dates as blue, disabled and ignores clicks on them", () => {
    const onChange = vi.fn();
    render(<BookingCalendar calendar={calendar} slot="day" onSlotChange={vi.fn()} value={{ start: null, end: null }} onChange={onChange} months={1} initialMonth="2027-01" />);
    const booked = cell("2027-01-11");
    expect(booked).toHaveClass("is-booked");
    expect(booked).toHaveAttribute("aria-disabled", "true");
    expect(booked).toHaveAttribute("title", "תפוס");
    fireEvent.click(booked);
    expect(onChange).not.toHaveBeenCalled();
    expect(cell("2027-01-13")).toHaveClass("is-closed");
  });

  it("re-renders night states when the slot switches", () => {
    const { rerender } = render(<BookingCalendar calendar={calendar} slot="day" onSlotChange={vi.fn()} value={{ start: null, end: null }} onChange={vi.fn()} months={1} initialMonth="2027-01" />);
    expect(cell("2027-01-10")).not.toHaveClass("is-booked");
    rerender(<BookingCalendar calendar={calendar} slot="night" onSlotChange={vi.fn()} value={{ start: null, end: null }} onChange={vi.fn()} months={1} initialMonth="2027-01" />);
    expect(cell("2027-01-10")).toHaveClass("is-booked");
    expect(cell("2027-01-11")).not.toHaveClass("is-booked");
  });

  it("calls onSlotChange from the day/night toggle", () => {
    const onSlotChange = vi.fn();
    render(<BookingCalendar calendar={calendar} slot="day" onSlotChange={onSlotChange} value={{ start: null, end: null }} onChange={vi.fn()} months={1} initialMonth="2027-01" />);
    fireEvent.click(screen.getByRole("button", { name: /לילה/ }));
    expect(onSlotChange).toHaveBeenCalledWith("night");
  });

  it("selects a start then an end", () => {
    const onChange = vi.fn();
    const { rerender } = render(<BookingCalendar calendar={calendar} slot="night" onSlotChange={vi.fn()} value={{ start: null, end: null }} onChange={onChange} months={1} initialMonth="2027-01" />);
    fireEvent.click(cell("2027-01-11"));
    expect(onChange).toHaveBeenLastCalledWith({ start: "2027-01-11", end: null });
    rerender(<BookingCalendar calendar={calendar} slot="night" onSlotChange={vi.fn()} value={{ start: "2027-01-11", end: null }} onChange={onChange} months={1} initialMonth="2027-01" />);
    fireEvent.click(cell("2027-01-13"));
    expect(onChange).toHaveBeenLastCalledWith({ start: "2027-01-11", end: "2027-01-13" });
  });

  it("disables dates past the first unavailable date once a start is chosen", () => {
    render(<BookingCalendar calendar={calendar} slot="day" onSlotChange={vi.fn()} value={{ start: "2027-01-12", end: null }} onChange={vi.fn()} months={1} initialMonth="2027-01" />);
    expect(cell("2027-01-10")).toHaveAttribute("aria-disabled", "false");
    expect(cell("2027-01-13")).toHaveAttribute("aria-disabled", "true");
  });
});
