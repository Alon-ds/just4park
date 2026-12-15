import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { Booking } from "../types";
import { MyBookingsPage } from "./MyBookingsPage";

const myBookings = vi.fn();
const cancelBooking = vi.fn();
const getListing = vi.fn();
const listingImages = vi.fn();
vi.mock("../api/services", () => ({
  marketplaceApi: {
    myBookings: () => myBookings(),
    cancelBooking: (id: string) => cancelBooking(id),
    getListing: (id: string) => getListing(id),
    listingImages: (id: string) => listingImages(id),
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
    getListing.mockReset().mockRejectedValue(new Error("not configured"));
    listingImages.mockReset().mockResolvedValue([]);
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

  it("shows the approved parking cover in driver reservations", async () => {
    getListing.mockResolvedValue({
      id: "l1", host_id: "host-1", lat: 32.07, lon: 34.77, city: "tel_aviv", access_type: "gate_code", state: "active",
      vehicle_limits: null, parking_right_type: "owned", rental_eligibility: "permitted", availability_windows: [],
      listing_metadata: { title: "חניה מקורה", approved_demo_media: { asset_key: "approved:DEMO-001", image_id: "img-1", filename: "approved.webp", sha256: "abc", alt_he: "חניה מקורה עם שער", ai_generated: true, illustrative_only: true } },
    });
    listingImages.mockResolvedValue([{ id: "img-1", listing_id: "l1", content_type: "image/webp", size_bytes: 20, position: 0, is_cover: true, url: "/v1/listings/l1/images/img-1/content" }]);
    renderPage();
    expect(await screen.findAllByRole("img", { name: /חניה מקורה עם שער/ })).toHaveLength(2);
    expect(screen.getAllByText("נוצר ב־AI · להמחשה")).toHaveLength(2);
  });

  it("shows a calendar range booking as one row with its day count and summed total", async () => {
    const group = (i: number): Booking => ({
      ...confirmed,
      id: `g-${i}`,
      start_at: `2027-01-1${i}T05:00:00Z`, // 07:00 in Jerusalem: day slots
      end_at: `2027-01-1${i}T17:00:00Z`,
      total: "40.00",
      booking_group_id: "group-1",
    });
    myBookings.mockResolvedValue([group(2), group(0), group(1)]);
    render(<MemoryRouter><MyBookingsPage /></MemoryRouter>);
    const items = await screen.findAllByTestId("booking-item");
    expect(items).toHaveLength(1);
    expect(within(items[0]).getByText(/3 ימים/)).toBeVisible();
    expect(within(items[0]).getByText(/120\.00/)).toBeVisible();
  });
});
