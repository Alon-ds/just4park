import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import type { Booking, Listing, User } from "../types";
import { HostPage } from "./HostPage";

const me = vi.fn();
const becomeHost = vi.fn();
const myListings = vi.fn();
const listingBookings = vi.fn();

vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  getToken: () => "tok",
  setToken: vi.fn(),
  setUnauthorizedHandler: vi.fn(),
}));
vi.mock("../api/services", () => ({
  usersApi: { me: () => me(), becomeHost: () => becomeHost() },
  marketplaceApi: {
    myListings: () => myListings(),
    listingBookings: (id: string) => listingBookings(id),
    createListing: vi.fn(),
    setListingState: vi.fn(),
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
  });

  it("offers become-host to a driver-only user and then shows the host UI", async () => {
    me.mockResolvedValueOnce(driver).mockResolvedValue(host);
    becomeHost.mockResolvedValue(host);
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: he.host.becomeHost }));
    expect(becomeHost).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("heading", { name: he.host.createHeading })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: he.host.becomeHost })).not.toBeInTheDocument();
  });

  it("shows the bookings of each listing for a host", async () => {
    me.mockResolvedValue(host);
    renderPage();
    await waitFor(() => expect(listingBookings).toHaveBeenCalledWith("l1"));
    const item = await screen.findByTestId("listing-booking");
    expect(item).toHaveTextContent(he.booking.statusValues.confirmed);
    expect(item).toHaveTextContent("20.00");
  });

  it("shows an unpublished draft without a publication shortcut", async () => {
    me.mockResolvedValue(host);
    myListings.mockResolvedValue([{ ...listing, state: "draft" }]);
    listingBookings.mockResolvedValue([]);
    renderPage();
    const item = await screen.findByTestId("my-listing");
    expect(item).toHaveTextContent(he.host.state.draft);
    expect(screen.queryByRole("button", { name: he.host.resume })).not.toBeInTheDocument();
  });
});
