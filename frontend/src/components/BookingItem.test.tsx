import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { Booking } from "../types";
import { BookingItem } from "./BookingItem";

const base: Booking = {
  id: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
  listing_id: "l1",
  start_at: "2026-12-01T08:00:00Z",
  end_at: "2026-12-01T10:00:00Z",
  status: "confirmed",
  payment_status: "paid",
  nav_lat: 32.07,
  nav_lon: 34.77,
  total: "25.50",
};

function renderItem(booking: Booking, onCancel?: (b: Booking) => void) {
  return render(
    <MemoryRouter>
      <BookingItem booking={booking} testId="item" onCancel={onCancel} />
    </MemoryRouter>,
  );
}

describe("BookingItem", () => {
  it("renders confirmed booking with navigate and cancel buttons", () => {
    renderItem(base, vi.fn());
    expect(screen.getByTestId("item")).toHaveTextContent("25.50");
    expect(screen.getByRole("link", { name: he.bookings.navigate })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: he.bookings.cancel })).toBeInTheDocument();
  });

  it("renders cancelled booking without cancel button", () => {
    renderItem({ ...base, status: "cancelled" }, vi.fn());
    expect(screen.queryByRole("button", { name: he.bookings.cancel })).not.toBeInTheDocument();
  });

  it("renders pending booking with cancel button", () => {
    renderItem({ ...base, status: "pending" }, vi.fn());
    expect(screen.getByRole("button", { name: he.bookings.cancel })).toBeInTheDocument();
  });

  it("renders declined booking without cancel button", () => {
    renderItem({ ...base, status: "declined" }, vi.fn());
    expect(screen.queryByRole("button", { name: he.bookings.cancel })).not.toBeInTheDocument();
  });

  it("renders expired booking with its terminal status label", () => {
    renderItem({ ...base, status: "expired" }, vi.fn());
    expect(screen.getByText(he.booking.statusValues.expired)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: he.bookings.cancel })).not.toBeInTheDocument();
  });

  it("calls onCancel when cancel button is clicked", async () => {
    const onCancel = vi.fn();
    const user = userEvent.setup();
    renderItem(base, onCancel);
    await user.click(screen.getByRole("button", { name: he.bookings.cancel }));
    expect(onCancel).toHaveBeenCalledWith(base);
  });

  it("hides action buttons when onCancel is not provided", () => {
    renderItem(base);
    expect(screen.queryByRole("button", { name: he.bookings.cancel })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: he.bookings.navigate })).not.toBeInTheDocument();
  });

  it("displays correct status badge for each status", () => {
    for (const [status, expected] of [
      ["confirmed", "status-AVAILABLE"],
      ["in_use", "status-AVAILABLE"],
      ["cancelled", "status-FULL"],
      ["declined", "status-FULL"],
      ["expired", "status-FULL"],
      ["completed", "status-LIMITED"],
      ["pending", "status-UNKNOWN"],
    ] as const) {
      const { unmount } = renderItem({ ...base, status });
      const badge = screen.getByText(he.booking.statusValues[status] ?? status);
      expect(badge.className).toContain(expected);
      unmount();
    }
  });
});
