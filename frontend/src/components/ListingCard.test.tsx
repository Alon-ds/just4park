import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { he } from "../i18n/he";
import type { ListingSearchItem } from "../types";
import { ListingCard } from "./ListingCard";

const listing: ListingSearchItem = {
  id: "l1",
  lat: 32.07,
  lon: 34.77,
  city: "tel_aviv",
  access_type: "gate_code",
  total: "15.50",
  distance_m: 350,
  package_type: "hourly",
  listing_metadata: null,
  images: [],
};

describe("ListingCard", () => {
  it("renders price and distance", () => {
    render(
      <MemoryRouter>
        <ListingCard listing={listing} startAt="2026-12-03T08:00:00Z" endAt="2026-12-03T10:00:00Z" />
      </MemoryRouter>,
    );
    expect(screen.getByText(/15\.50/)).toBeInTheDocument();
    expect(screen.getByText(/350/)).toBeInTheDocument();
  });

  it("renders book link with correct query params", () => {
    render(
      <MemoryRouter>
        <ListingCard listing={listing} startAt="2026-12-03T08:00:00Z" endAt="2026-12-03T10:00:00Z" />
      </MemoryRouter>,
    );
    const link = screen.getByRole("link", { name: he.listing.book });
    expect(link.getAttribute("href")).toContain("listing=l1");
    expect(link.getAttribute("href")).toContain("start=");
  });

  it("applies selected class when selected", () => {
    render(
      <MemoryRouter>
        <ListingCard listing={listing} startAt="2026-12-03T08:00:00Z" endAt="2026-12-03T10:00:00Z" selected />
      </MemoryRouter>,
    );
    expect(screen.getByTestId("listing-card").className).toContain("selected");
  });
});
