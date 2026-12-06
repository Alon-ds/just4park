import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { Booking } from "../types";
import { BookingPage } from "./BookingPage";

const confirmBooking = vi.fn();
const requestBooking = vi.fn();
const getQuote = vi.fn();
vi.mock("../api/services", () => ({
  marketplaceApi: {
    createQuote: vi.fn(),
    requestBooking: (...args: unknown[]) => requestBooking(...args),
    getQuote: (...args: unknown[]) => getQuote(...args),
    confirmBooking: (...args: unknown[]) => confirmBooking(...args),
    cancelBooking: vi.fn(),
  },
}));

const booking: Booking = {
  id: "11111111-2222-3333-4444-555555555555",
  listing_id: "l1",
  start_at: "2026-12-01T08:00:00Z",
  end_at: "2026-12-01T10:00:00Z",
  status: "confirmed",
  payment_status: "paid",
  nav_lat: 32.07,
  nav_lon: 34.77,
  total: "20.00",
};

describe("BookingPage", () => {
  beforeEach(() => {
    confirmBooking.mockReset();
    requestBooking.mockReset();
    sessionStorage.clear();
    getQuote.mockReset();
    getQuote.mockResolvedValue({
      id: "q-1",
      listing_id: "l1",
      start_at: "2026-12-01T08:00:00Z",
      end_at: "2026-12-01T10:00:00Z",
      total: "20.00",
      expires_at: new Date(Date.now() + 10 * 60_000).toISOString(),
    });
    let n = 0;
    vi.spyOn(crypto, "randomUUID").mockImplementation(() => `key-${++n}` as `${string}-${string}-${string}-${string}-${string}`);
  });

  afterEach(() => vi.unstubAllEnvs());

  it("keeps the request option hidden by default", async () => {
    vi.stubEnv("VITE_REQUEST_BOOKING_ENABLED", "false");
    render(
      <MemoryRouter initialEntries={["/book?quote=q-1"]}>
        <BookingPage />
      </MemoryRouter>,
    );
    await screen.findByRole("button", { name: he.booking.confirm });
    expect(screen.queryByRole("button", { name: he.booking.requestApproval })).not.toBeInTheDocument();
  });

  it("uses the request endpoint and displays the pending state only when enabled", async () => {
    vi.stubEnv("VITE_REQUEST_BOOKING_ENABLED", "true");
    requestBooking.mockResolvedValueOnce({ ...booking, status: "pending", payment_status: "pending" });
    render(
      <MemoryRouter initialEntries={["/book?quote=q-1"]}>
        <BookingPage />
      </MemoryRouter>,
    );
    await userEvent.click(await screen.findByRole("button", { name: he.booking.requestApproval }));
    expect(await screen.findByRole("heading", { name: he.booking.statusValues.pending })).toBeVisible();
    expect(requestBooking).toHaveBeenCalledWith("q-1", "key-1");
    expect(confirmBooking).not.toHaveBeenCalled();
  });

  it("reuses the same idempotency key when a failed confirm is retried", async () => {
    confirmBooking.mockRejectedValueOnce(new Error("network down")).mockResolvedValueOnce(booking);
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/book?quote=q-1"]}>
        <BookingPage />
      </MemoryRouter>,
    );

    await user.click(await screen.findByRole("button", { name: he.booking.confirm }));
    await user.click(await screen.findByRole("button", { name: he.booking.retryConfirm }));
    await waitFor(() => expect(screen.getByText(he.booking.confirmed)).toBeInTheDocument(), { timeout: 4000 });

    expect(confirmBooking).toHaveBeenCalledTimes(2);
    expect(confirmBooking.mock.calls[0]).toEqual(["q-1", "key-1"]);
    expect(confirmBooking.mock.calls[1]).toEqual(["q-1", "key-1"]);
  });

  it("shows a Hebrew message on 409", async () => {
    confirmBooking.mockRejectedValueOnce(
      Object.assign(new Error("409"), { isAxiosError: true, response: { status: 409, data: {} } }),
    );
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/book?quote=q-1"]}>
        <BookingPage />
      </MemoryRouter>,
    );
    await user.click(await screen.findByRole("button", { name: he.booking.confirm }));
    expect(await screen.findByRole("alert")).toHaveTextContent(he.booking.conflict);
    // A retry cannot succeed: offer going back to the search instead.
    expect(screen.queryByRole("button", { name: he.booking.retryConfirm })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: he.booking.confirm })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: he.booking.backToSearch })).toHaveAttribute("href", "/");
  });

  it("loads the quote from /book?quote=<id> and shows total and expiry countdown", async () => {
    render(
      <MemoryRouter initialEntries={["/book?quote=q-1"]}>
        <BookingPage />
      </MemoryRouter>,
    );
    expect(await screen.findByTestId("countdown")).toBeInTheDocument();
    expect(getQuote).toHaveBeenCalledWith("q-1");
    expect(screen.getByText(/20\.00/)).toBeInTheDocument();
  });

  it("shows an error when the quote cannot be loaded", async () => {
    getQuote.mockReset();
    getQuote.mockRejectedValueOnce(new Error("nope"));
    render(
      <MemoryRouter initialEntries={["/book?quote=q-x"]}>
        <BookingPage />
      </MemoryRouter>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(he.booking.quoteFailed);
  });

  it("shows error when missing required params", () => {
    render(
      <MemoryRouter initialEntries={["/book"]}>
        <BookingPage />
      </MemoryRouter>,
    );
    expect(screen.getByText(he.booking.missingParams)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: he.booking.backToSearch })).toHaveAttribute("href", "/");
  });

  it("shows cancel confirmation dialog after booking is confirmed", async () => {
    confirmBooking.mockResolvedValueOnce(booking);
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/book?quote=q-1"]}>
        <BookingPage />
      </MemoryRouter>,
    );
    await user.click(await screen.findByRole("button", { name: he.booking.confirm }));
    await waitFor(() => expect(screen.getByText(he.booking.confirmed)).toBeInTheDocument(), { timeout: 4000 });
    await user.click(screen.getByRole("button", { name: he.booking.cancelBooking }));
    expect(screen.getByText(he.bookings.cancelConfirm)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: he.common.yes })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: he.common.no })).toBeInTheDocument();
  });

  it("shows navigate link after booking is confirmed", async () => {
    confirmBooking.mockResolvedValueOnce(booking);
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/book?quote=q-1"]}>
        <BookingPage />
      </MemoryRouter>,
    );
    await user.click(await screen.findByRole("button", { name: he.booking.confirm }));
    await waitFor(() => expect(screen.getByText(he.booking.confirmed)).toBeInTheDocument(), { timeout: 4000 });
    const navLink = screen.getByRole("link", { name: he.booking.navigate });
    expect(navLink).toBeInTheDocument();
    expect(navLink).toHaveAttribute("target", "_blank");
    expect(navLink).toHaveAttribute("href", expect.stringContaining("32.07"));
  });
});
