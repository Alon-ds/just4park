import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import type { AvailabilityWindow, Booking, Listing, User } from "../types";
import { HostPage } from "./HostPage";

const me = vi.fn();
const becomeHost = vi.fn();
const myListings = vi.fn();
const listingBookings = vi.fn();
const listingImages = vi.fn();

vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  getToken: () => "tok",
  setToken: vi.fn(),
  setUnauthorizedHandler: vi.fn(),
}));
const updateListingWindows = vi.fn();
const approveBooking = vi.fn();
const declineBooking = vi.fn();
vi.mock("../api/services", () => ({
  usersApi: { me: () => me(), becomeHost: () => becomeHost() },
  marketplaceApi: {
    myListings: () => myListings(),
    listingBookings: (id: string) => listingBookings(id),
    listingImages: (id: string) => listingImages(id),
    createListing: vi.fn(),
    setListingState: vi.fn(),
    updateListingWindows: (id: string, windows: unknown) => updateListingWindows(id, windows),
    approveBooking: (id: string) => approveBooking(id),
    declineBooking: (id: string) => declineBooking(id),
  },
}));
vi.mock("../components/Map", () => ({ Map: () => <div data-testid="map" /> }));

const driver: User = { id: "u1", email: "d@x.com", roles: ["driver"] };
const host: User = { ...driver, roles: ["driver", "host"] };
const listing: Listing = {
  id: "l1",
  host_id: "u1",
  lat: 32.07,
  lon: 34.77,
  city: "tel_aviv",
  access_type: "gate",
  state: "active",
  vehicle_limits: null,
  parking_right_type: "owned",
  rental_eligibility: "permitted",
  listing_metadata: null,
  availability_windows: [],
};
const booking: Booking = {
  id: "b1",
  listing_id: "l1",
  start_at: "2026-12-01T08:00:00Z",
  end_at: "2026-12-01T10:00:00Z",
  status: "confirmed",
  payment_status: "paid",
  nav_lat: 32.07,
  nav_lon: 34.77,
  total: "20.00",
};

function renderPage() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <HostPage />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("HostPage", () => {
  beforeEach(() => {
    me.mockReset();
    becomeHost.mockReset();
    myListings.mockReset().mockResolvedValue([listing]);
    listingBookings.mockReset().mockResolvedValue([booking]);
    listingImages.mockReset().mockResolvedValue([]);
  });

  it("offers become-host to a driver-only user and then shows the host UI", async () => {
    me.mockResolvedValueOnce(driver).mockResolvedValue(host);
    becomeHost.mockResolvedValue(host);
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: he.host.becomeHost }));
    expect(becomeHost).toHaveBeenCalledTimes(1);
    await user.click(await screen.findByRole("button", { name: "הוספת חניה חדשה" }));
    expect(await screen.findByRole("heading", { name: he.host.createHeading })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: he.host.becomeHost })).not.toBeInTheDocument();
  });

  it("shows the bookings of each listing for a host", async () => {
    me.mockResolvedValue(host);
    renderPage();
    await userEvent.setup().click(await screen.findByRole("button", { name: "החניות שלי" }));
    await waitFor(() => expect(listingBookings).toHaveBeenCalledWith("l1"));
    const item = await screen.findByTestId("listing-booking");
    expect(item).toHaveTextContent(he.booking.statusValues.confirmed);
    expect(item).toHaveTextContent("20.00");
  });

  it("renders an uploaded cover from the owner-only media API in host listing management", async () => {
    me.mockResolvedValue(host);
    myListings.mockResolvedValue([{ ...listing, listing_metadata: { title: "חניה מקורה", approved_demo_media: { asset_key: "approved:DEMO-001", image_id: "img-1", filename: "approved.webp", sha256: "abc", alt_he: "חניה מקורה עם שער", ai_generated: true, illustrative_only: true } } }]);
    listingImages.mockResolvedValue([{ id: "img-1", listing_id: "l1", content_type: "image/webp", size_bytes: 20, position: 0, is_cover: true, url: "/v1/listings/l1/images/img-1/content" }]);
    renderPage();
    await userEvent.setup().click(await screen.findByRole("button", { name: "החניות שלי" }));
    expect(await screen.findByRole("img", { name: /חניה מקורה עם שער/ })).toBeInTheDocument();
    expect(screen.getByText("נוצר ב־AI · להמחשה")).toBeInTheDocument();
  });

  it("shows confirmation when pausing a listing with active bookings", async () => {
    me.mockResolvedValue(host);
    renderPage();
    await userEvent.setup().click(await screen.findByRole("button", { name: "החניות שלי" }));
    await waitFor(() => expect(listingBookings).toHaveBeenCalled());
    const pauseBtn = await screen.findByRole("button", { name: he.host.pause });
    const user = userEvent.setup();
    await user.click(pauseBtn);
    expect(await screen.findByText(he.host.pauseConfirm)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: he.common.yes })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: he.common.no })).toBeInTheDocument();
  });

  it("shows approve and decline buttons for pending booking requests", async () => {
    const pendingBooking: Booking = { ...booking, id: "b-pending", status: "pending", payment_status: "pending" };
    me.mockResolvedValue(host);
    listingBookings.mockResolvedValue([pendingBooking]);
    renderPage();
    await userEvent.setup().click(await screen.findByRole("button", { name: "שיחות" }));
    expect(await screen.findByRole("button", { name: he.host.requestApprove })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: he.host.requestReject })).toBeInTheDocument();
  });

  it("calls approveBooking API when approve button is clicked", async () => {
    const pendingBooking: Booking = { ...booking, id: "b-pending", status: "pending", payment_status: "pending" };
    me.mockResolvedValue(host);
    listingBookings.mockResolvedValue([pendingBooking]);
    approveBooking.mockResolvedValue({ ...pendingBooking, status: "confirmed" });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "שיחות" }));
    await user.click(await screen.findByRole("button", { name: he.host.requestApprove }));
    expect(approveBooking).toHaveBeenCalledWith("b-pending");
  });

  it("calls declineBooking API when decline button is clicked", async () => {
    const pendingBooking: Booking = { ...booking, id: "b-pending", status: "pending", payment_status: "pending" };
    me.mockResolvedValue(host);
    listingBookings.mockResolvedValue([pendingBooking]);
    declineBooking.mockResolvedValue({ ...pendingBooking, status: "declined" });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "שיחות" }));
    await user.click(await screen.findByRole("button", { name: he.host.requestReject }));
    expect(declineBooking).toHaveBeenCalledWith("b-pending");
  });

  it("reloads requests and keeps the error visible when approval fails", async () => {
    const pendingBooking: Booking = { ...booking, id: "b-pending", status: "pending", payment_status: "pending" };
    me.mockResolvedValue(host);
    listingBookings
      .mockResolvedValueOnce([pendingBooking])
      .mockResolvedValue([{ ...pendingBooking, status: "declined", payment_status: "failed" }]);
    approveBooking.mockRejectedValue(new Error("Booking request has expired"));
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "שיחות" }));
    await user.click(await screen.findByRole("button", { name: he.host.requestApprove }));
    await waitFor(() => expect(screen.queryByTestId("booking-request")).not.toBeInTheDocument());
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("routes availability management to the calendar instead of expanding every window in the listing card", async () => {
    const window1: AvailabilityWindow = { id: "w1", start_at: "2026-12-05T08:00:00Z", end_at: "2026-12-05T18:00:00Z", package_type: "hourly", price: "10.00" };
    const window2: AvailabilityWindow = { id: "w2", start_at: "2026-12-06T08:00:00Z", end_at: "2026-12-06T18:00:00Z", package_type: "hourly", price: "10.00" };
    const listingWithWindows: Listing = { ...listing, availability_windows: [window1, window2] };
    me.mockResolvedValue(host);
    myListings.mockResolvedValue([listingWithWindows]);
    updateListingWindows.mockResolvedValue(listingWithWindows);
    renderPage();
    await userEvent.setup().click(await screen.findByRole("button", { name: "החניות שלי" }));
    expect(await screen.findByRole("button", { name: "ניהול זמינות ביומן" })).toBeInTheDocument();
  });

  it("shows the first demo gallery image on a host listing card", async () => {
    const listingWithGallery: Listing = {
      ...listing,
      listing_metadata: { title: "חניה לדוגמה", gallery_image_urls: ["/demo-parking/demo-001-1.svg"] },
    };
    me.mockResolvedValue(host);
    myListings.mockResolvedValue([listingWithGallery]);
    renderPage();
    await userEvent.setup().click(await screen.findByRole("button", { name: "החניות שלי" }));
    const cover = await screen.findByAltText("חניה לדוגמה · תמונת המחשה");
    expect(cover).toHaveAttribute("src", "/demo-parking/demo-001-1.svg");
  });

  it("shows an unpublished draft without a publication shortcut", async () => {
    me.mockResolvedValue(host);
    myListings.mockResolvedValue([{ ...listing, state: "draft" }]);
    listingBookings.mockResolvedValue([]);
    renderPage();
    await userEvent.setup().click(await screen.findByRole("button", { name: "החניות שלי" }));
    const item = await screen.findByTestId("my-listing");
    expect(item).toHaveTextContent(he.host.state.draft);
    expect(screen.queryByRole("button", { name: he.host.resume })).not.toBeInTheDocument();
  });
});
