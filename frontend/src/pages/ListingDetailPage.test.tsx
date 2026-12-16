import { AxiosError, AxiosHeaders } from "axios";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ListingDetailPage } from "./ListingDetailPage";

const { getListing, listingImages, listingCalendar, bookSlotRange } = vi.hoisted(() => ({ getListing: vi.fn(), listingImages: vi.fn(), listingCalendar: vi.fn(), bookSlotRange: vi.fn() }));
vi.mock("../api/services", () => ({ marketplaceApi: { getListing, listingImages, listingCalendar, bookSlotRange } }));

function calDay(date: string, day = "free", night = "free") {
  return { date, day, night, day_price: day === "free" ? "40.00" : null, night_price: night === "free" ? "25.00" : null };
}
const calendar = {
  listing_id: "l1",
  monthly_price: null,
  days: [calDay("2030-01-10"), calDay("2030-01-11"), calDay("2030-01-12"), calDay("2030-01-13", "booked"), calDay("2030-01-14")],
};

function conflict(message: string) {
  const error = new AxiosError("conflict", "ERR_BAD_REQUEST", undefined, undefined, {
    status: 409, statusText: "Conflict", headers: {}, config: { headers: new AxiosHeaders() },
    data: { error: { code: "CONFLICT", message } },
  });
  return error;
}

function renderPage() {
  render(<MemoryRouter initialEntries={["/parking/l1"]}><Routes><Route path="/parking/:listingId" element={<ListingDetailPage/>}/></Routes></MemoryRouter>);
}

const listing = {
  id: "l1", host_id: "h1", lat: 32.077, lon: 34.774, city: "tel_aviv", access_type: "gate_code", state: "active" as const,
  vehicle_limits: { max_length_m: 5 }, parking_right_type: "owned", rental_eligibility: "permitted",
  listing_metadata: { title: "חניה ליד דיזנגוף", area: "כיכר דיזנגוף", description: "חניה מקורה באזור מרכזי.", dimensions: "2.5 × 5 מ׳", image_url: "/demo-parking/demo-001.svg", price_ils: { hourly: 12 }, coordinates_approximate: true },
  availability_windows: [{ id: "w1", start_at: "2030-01-01T06:00:00Z", end_at: "2030-01-01T20:00:00Z", package_type: "hourly", price: "12.00" }],
};

describe("ListingDetailPage", () => {
  beforeEach(() => {
    getListing.mockReset().mockResolvedValue(listing);
    listingImages.mockReset().mockResolvedValue([]);
    listingCalendar.mockReset().mockResolvedValue(calendar);
    bookSlotRange.mockReset();
  });
  it("loads the listing gallery and price without the hourly booking form", async () => {
    render(<MemoryRouter initialEntries={["/parking/l1"]}><Routes><Route path="/parking/:listingId" element={<ListingDetailPage/>}/></Routes></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "חניה ליד דיזנגוף" })).toBeVisible();
    expect(screen.getByText("מידות: 2.5 × 5 מ׳")).toBeVisible();
    expect(screen.getAllByAltText("חניה ליד דיזנגוף · המחשה")).toHaveLength(2);
    expect(screen.queryByText("הזמנה לפי שעות")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "חישוב מחיר וזמינות" })).not.toBeInTheDocument();
  });

  it("shows a calendar-specific failure and retries successfully", async () => {
    listingCalendar.mockRejectedValueOnce(new Error("calendar unavailable"));
    renderPage();
    expect(await screen.findByText("לא ניתן לטעון את יומן הזמינות כרגע.")).toBeVisible();
    expect(screen.queryByText("משהו השתבש. נסו שוב.")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "להזמנה" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "נסה שוב" }));
    expect(await screen.findByTestId("cal-2030-01-10")).toBeVisible();
    expect(screen.queryByText("לא ניתן לטעון את יומן הזמינות כרגע.")).not.toBeInTheDocument();
    expect(listingCalendar).toHaveBeenCalledTimes(2);
  });

  it("books a range of days from the calendar and shows count and total", async () => {
    renderPage();
    fireEvent.click(await screen.findByTestId("cal-2030-01-10"));
    fireEvent.click(screen.getByTestId("cal-2030-01-12"));
    expect(screen.getByText("3 ימים")).toBeVisible();
    expect(screen.getByText("₪120.00")).toBeVisible();
    bookSlotRange.mockResolvedValue({ booking_group_id: "g1", listing_id: "l1", slot: "day", start_date: "2030-01-10", end_date: "2030-01-12", nights_or_days: 3, total: "120.00", bookings: [] });
    fireEvent.click(screen.getByRole("button", { name: "להזמנה" }));
    await waitFor(() => expect(bookSlotRange).toHaveBeenCalledWith(expect.objectContaining({ listing_id: "l1", slot: "day", start_date: "2030-01-10", end_date: "2030-01-12" })));
    expect(await screen.findByRole("link", { name: "להזמנות שלי" })).toHaveAttribute("href", "/bookings");
  });

  it("shows which date was taken on a conflict and reloads the calendar", async () => {
    renderPage();
    fireEvent.click(await screen.findByTestId("cal-2030-01-10"));
    fireEvent.click(screen.getByTestId("cal-2030-01-11"));
    bookSlotRange.mockRejectedValue(conflict("2030-01-11 is already booked"));
    fireEvent.click(screen.getByRole("button", { name: "להזמנה" }));
    expect(await screen.findByText("התאריך 2030-01-11 נתפס בינתיים. בחר טווח אחר.")).toBeVisible();
    expect(listingCalendar).toHaveBeenCalledTimes(2);
  });
});
