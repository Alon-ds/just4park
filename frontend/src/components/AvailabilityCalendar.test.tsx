import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { he } from "../i18n/he";
import type { AvailabilityWindow } from "../types";
import { AvailabilityCalendar } from "./AvailabilityCalendar";

const window1: AvailabilityWindow = {
  id: "w1",
  start_at: "2026-12-03T08:00:00Z",
  end_at: "2026-12-03T18:00:00Z",
  package_type: "hourly",
  price: "15.00",
};

describe("AvailabilityCalendar", () => {
  it("renders a calendar with day labels", () => {
    render(<AvailabilityCalendar windows={[window1]} />);
    const cal = screen.getByRole("img", { name: he.host.calendarLabel });
    expect(cal).toBeInTheDocument();
    for (const dayLabel of he.routines.daysShort) {
      expect(screen.getByText(dayLabel)).toBeInTheDocument();
    }
  });

  it("renders without windows", () => {
    render(<AvailabilityCalendar windows={[]} />);
    expect(screen.getByRole("img", { name: he.host.calendarLabel })).toBeInTheDocument();
  });
});
