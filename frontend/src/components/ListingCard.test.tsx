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

  it("shows the approved AI demo cover with its manifest alternative text", () => {
    const withApprovedMedia: ListingSearchItem = {
      ...listing,
      listing_metadata: {
        title: "חניה מקורה",
        approved_demo_media: {
          asset_key: "just4park-approved-parking-media-v1:DEMO-001",
          image_id: "image-1",
          filename: "demo-001.webp",
          sha256: "abc",
          alt_he: "חניה מקורה עם שער",
          ai_generated: true,
          illustrative_only: true,
        },
      },
      images: [{ id: "image-1", listing_id: "l1", content_type: "image/webp", size_bytes: 10, position: 0, is_cover: true, url: "/v1/listings/l1/images/image-1/content" }],
    };
    render(<MemoryRouter><ListingCard listing={withApprovedMedia} startAt="2030-01-01T08:00:00Z" endAt="2030-01-01T10:00:00Z" /></MemoryRouter>);
    expect(screen.getByRole("img", { name: /חניה מקורה עם שער/ })).toBeInTheDocument();
    expect(screen.getAllByText("נוצר ב־AI · להמחשה").length).toBeGreaterThan(0);
  });
});
