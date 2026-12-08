import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { Booking } from "../types";
import { MyBookingsPage } from "./MyBookingsPage";

const myBookings = vi.fn();
const cancelBooking = vi.fn();
vi.mock("../api/services", () => ({
  marketplaceApi: {
    myBookings: () => myBookings(),
    cancelBooking: (id: string) => cancelBooking(id),
  },
}));

const confirmed: Booking = {
  id: "11111111-aaaa-bbbb-cccc-000000000001",
  listing_id: "l1",
  start_at: "2026-12-01T08:00:00Z", // 10:00 in Jerusalem
  end_at: "2026-12-01T10:00:00Z",
  status: "confirmed",
  payment_status: "paid",
  nav_lat: 32.07,
  nav_lon: 34.77,
  total: "20.00",
};
const cancelled: Booking = { ...confirmed, id: "22222222-aaaa-bbbb-cccc-000000000002", status: "cancelled" };

describe("MyBookingsPage", () => {
  beforeEach(() => {
    myBookings.mockReset().mockResolvedValue([confirmed, cancelled]);
    cancelBooking.mockReset();
    vi.spyOn(window, "confirm").mockReturnValue(true);
  });

  function renderPage() {
    return render(
      <MemoryRouter>
        <MyBookingsPage />
      </MemoryRouter>,
    );
  }

  it("lists bookings with Hebrew status, Jerusalem time and a navigate link", async () => {
    renderPage();
    const items = await screen.findAllByTestId("booking-item");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent(he.booking.statusValues.confirmed);
    expect(items[1]).toHaveTextContent(he.booking.statusValues.cancelled);
    expect(items[0]).toHaveTextContent("10:00");
    expect(within(items[0]).getByRole("link", { name: he.bookings.navigate })).toHaveAttribute(
      "href",
      "https://www.google.com/maps/dir/?api=1&destination=32.07,34.77",
    );
  });

  it("offers cancel only for confirmed bookings and updates the row", async () => {
    cancelBooking.mockResolvedValue({ ...confirmed, status: "cancelled" });
    const user = userEvent.setup();
    renderPage();
    const items = await screen.findAllByTestId("booking-item");
    expect(within(items[1]).queryByRole("button", { name: he.bookings.cancel })).not.toBeInTheDocument();
    await user.click(within(items[0]).getByRole("button", { name: he.bookings.cancel }));
    // Inline confirmation dialog appears
    const confirmBtn = await screen.findByRole("button", { name: he.common.yes });
    await user.click(confirmBtn);
    expect(cancelBooking).toHaveBeenCalledWith(confirmed.id);
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: he.bookings.cancel })).not.toBeInTheDocument(),
    );
  });

  it("shows an empty state", async () => {
    myBookings.mockResolvedValue([]);
    renderPage();
    expect(await screen.findByText(he.bookings.none)).toBeInTheDocument();
  });
});
