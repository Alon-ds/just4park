import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth/AuthProvider";
import { he } from "../i18n/he";
import type { SpotLot, User } from "../types";
import { ParkingSpotsPage } from "./ParkingSpotsPage";

const me = vi.fn();
const listLots = vi.fn();
const frame = vi.fn();

vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  getToken: () => "tok",
  setToken: vi.fn(),
  setUnauthorizedHandler: vi.fn(),
}));
vi.mock("../api/services", () => ({
  usersApi: { me: () => me() },
  spotsApi: { listLots: () => listLots(), frame: (k: string) => frame(k), streamToken: () => Promise.resolve({ token: "t".repeat(20), expires_in_s: 600 }) },
}));

const driver: User = { id: "u1", email: "d@x.com", roles: ["driver"] };

function lot(over: Partial<SpotLot> = {}): SpotLot {
  return {
    key: "demo-small", name: "מגרש הדגמה", status: "live", total: 14, occupied: 13, free: 1,
    occupancy_pct: 92.9, updated_at: 1, age_s: 0.5, video_time_s: 3, spots: [], history: [[1, 13], [3, 12]],
    error: null, ...over,
  };
}

function renderPage() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <ParkingSpotsPage />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("ParkingSpotsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    me.mockResolvedValue(driver);
    frame.mockResolvedValue(new Blob(["x"], { type: "image/jpeg" }));
  });

  it("shows free and occupied counts for the lot", async () => {
    listLots.mockResolvedValue([lot()]);
    renderPage();
    await waitFor(() => expect(screen.getByTestId("spots-free")).toHaveTextContent("1"));
    expect(screen.getByTestId("spots-occupied")).toHaveTextContent("13");
    expect(screen.getByText(he.spots.status.live)).toBeInTheDocument();
  });

  it("warns when the data is stale", async () => {
    listLots.mockResolvedValue([lot({ status: "stale", age_s: 99 })]);
    renderPage();
    expect(await screen.findByText(he.spots.staleWarning)).toBeInTheDocument();
  });

  it("streams the lot video for a regular (non-host) user", async () => {
    listLots.mockResolvedValue([lot()]);
    renderPage();
    const img = await screen.findByAltText(he.spots.frameAlt);
    expect(img.getAttribute("src")).toContain("/v1/cv/spots/lots/demo-small/stream?t=");
  });

  it("explains when no lot is configured", async () => {
    listLots.mockResolvedValue([]);
    renderPage();
    expect(await screen.findByText(he.spots.noLots)).toBeInTheDocument();
  });
});
