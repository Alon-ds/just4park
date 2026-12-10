import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ListingDetailPage } from "./ListingDetailPage";

const { getListing, listingImages, createQuote } = vi.hoisted(() => ({ getListing: vi.fn(), listingImages: vi.fn(), createQuote: vi.fn() }));
vi.mock("../api/services", () => ({ marketplaceApi: { getListing, listingImages, createQuote } }));

const listing = {
  id: "l1", host_id: "h1", lat: 32.077, lon: 34.774, city: "tel_aviv", access_type: "gate_code", state: "active" as const,
  vehicle_limits: { max_length_m: 5 }, parking_right_type: "owned", rental_eligibility: "permitted",
  listing_metadata: { title: "חניה ליד דיזנגוף", area: "כיכר דיזנגוף", description: "חניה מקורה באזור מרכזי.", dimensions: "2.5 × 5 מ׳", image_url: "/demo-parking/demo-001.svg", price_ils: { hourly: 12 }, coordinates_approximate: true },
  availability_windows: [],
};

describe("ListingDetailPage", () => {
  beforeEach(() => {
    getListing.mockReset().mockResolvedValue(listing);
    listingImages.mockReset().mockResolvedValue([]);
    createQuote.mockReset().mockResolvedValue({ id: "q1", listing_id: "l1", total: "24.00", start_at: "2030-01-01T08:00:00Z", end_at: "2030-01-01T10:00:00Z", expires_at: "2030-01-01T07:00:00Z" });
  });
  it("loads the listing gallery, price and host generated quote", async () => {
    render(<MemoryRouter initialEntries={["/parking/l1"]}><Routes><Route path="/parking/:listingId" element={<ListingDetailPage/>}/></Routes></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "חניה ליד דיזנגוף" })).toBeVisible();
    expect(screen.getByText("מידות: 2.5 × 5 מ׳")).toBeVisible();
    expect(screen.getAllByAltText("חניה ליד דיזנגוף · המחשה")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "חישוב מחיר וזמינות" }));
    expect(await screen.findByText(/24\.00/)).toBeVisible();
    expect(screen.getByRole("link", { name: "המשך להזמנה" }).getAttribute("href")).toBe("/book?quote=q1");
  });
});
