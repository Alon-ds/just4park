import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { SpotLot } from "../types";
import { ParkingSpotsPage } from "./ParkingSpotsPage";

let token: string | null = "tok";
vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  getToken: () => token,
}));

function lot(over: Partial<SpotLot> = {}): SpotLot {
  return {
    key: "demo-small", name: "מגרש הדגמה", status: "live", total: 14, occupied: 13, free: 1,
    occupancy_pct: 92.9, updated_at: 1, age_s: 0.5, video_time_s: 3, spots: [], history: [[1, 13], [3, 12]],
    error: null, ...over,
  };
}

function respond(routes: Record<string, unknown>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const hit = Object.keys(routes).find((k) => String(url).includes(k));
      if (!hit) return new Response("", { status: 404 });
      const body = routes[hit];
      return body instanceof Response ? body : new Response(JSON.stringify(body), { status: 200 });
    }),
  );
}

function renderPage() {
  return render(
    <MemoryRouter>
      <ParkingSpotsPage />
    </MemoryRouter>,
  );
}

describe("ParkingSpotsPage", () => {
  beforeEach(() => {
    token = "tok";
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows live counts and streams the lot video", async () => {
    respond({ "/spots/lots/demo-small/stream-token": { token: "t".repeat(20) }, "/spots/lots": [lot()] });
    renderPage();
    expect(await screen.findByTestId("spots-free")).toHaveTextContent("1");
    expect(screen.getByTestId("spots-occupied")).toHaveTextContent("13");
    const img = await screen.findByAltText(he.spots.frameAlt);
    expect(img.getAttribute("src")).toContain("/v1/cv/spots/lots/demo-small/stream?t=");
  });

  it("warns when the live data is stale", async () => {
    respond({ "/spots/lots/demo-small/stream-token": { token: "t".repeat(20) }, "/spots/lots": [lot({ status: "stale", age_s: 99 })] });
    renderPage();
    expect(await screen.findByText(he.spots.staleWarning)).toBeInTheDocument();
  });

  it("falls back to the recorded clip when the live service fails", async () => {
    respond({ "/spots/lots": new Response("", { status: 500 }), "/lot-demo/lot-demo.json": { total: 513, timeline: [[0, 190, 323]] } });
    renderPage();
    expect(await screen.findByText(he.spots.recordedNote, { exact: false })).toBeInTheDocument();
    expect(await screen.findByTestId("spots-free")).toHaveTextContent("190");
  });

  it("uses the recorded clip when nobody is signed in", async () => {
    token = null;
    respond({ "/lot-demo/lot-demo.json": { total: 513, timeline: [[0, 190, 323]] } });
    renderPage();
    expect(await screen.findByText(he.spots.recordedBadge)).toBeInTheDocument();
  });
});
