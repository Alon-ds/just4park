import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { SavedLocation } from "../types";

const api = vi.hoisted(() => ({
  list: vi.fn(),
  create: vi.fn(),
  update: vi.fn(),
  remove: vi.fn(),
}));
vi.mock("../api/services", () => ({ savedLocationsApi: api }));
vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  getToken: () => "tok",
  setToken: vi.fn(),
  setUnauthorizedHandler: vi.fn(),
}));
vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "a@b.com", roles: ["driver"] },
    logout: vi.fn(),
    hasRole: () => false,
  }),
}));
vi.mock("./AddressInput", () => ({
  AddressInput: ({ value, onChange, ariaLabel }: { value: string; onChange: (a: string, c: { lat: number; lon: number } | null) => void; ariaLabel: string }) => (
    <input
      aria-label={ariaLabel}
      value={value}
      onChange={(e) => onChange(e.target.value, e.target.value ? { lat: 32.07, lon: 34.77 } : null)}
    />
  ),
}));
vi.mock("../lib/savedLocations", () => ({
  listSavedLocations: () => [],
  deleteSavedLocation: vi.fn(),
}));

import { SavedLocationsPanel } from "./SavedLocationsPanel";

const t = he.savedLocations;

const home: SavedLocation = { id: "sl1", slot: "home", name: "\u05d1\u05d9\u05ea", address: "\u05e8\u05d7\u05d5\u05d1 1", lat: 32.07, lon: 34.77 };
const work: SavedLocation = { id: "sl2", slot: "work", name: "\u05e2\u05d1\u05d5\u05d3\u05d4", address: "\u05d4\u05e8\u05e6\u05dc 10", lat: 32.08, lon: 34.78 };

function renderPanel() {
  return render(
    <MemoryRouter>
      <SavedLocationsPanel />
    </MemoryRouter>,
  );
}

describe("SavedLocationsPanel", () => {
  beforeEach(() => {
    api.list.mockReset().mockResolvedValue([home, work]);
    api.create.mockReset();
    api.update.mockReset();
    api.remove.mockReset();
  });

  it("displays saved locations with names", async () => {
    renderPanel();
    expect(await screen.findByText("\u05d1\u05d9\u05ea")).toBeInTheDocument();
    expect(screen.getByText("\u05e2\u05d1\u05d5\u05d3\u05d4")).toBeInTheDocument();
  });

  it("hides home/work buttons when both exist", async () => {
    renderPanel();
    await screen.findByText("\u05d1\u05d9\u05ea");
    expect(screen.queryByRole("button", { name: `+ ${t.home}` })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: `+ ${t.work}` })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: t.addPlace })).toBeInTheDocument();
  });

  it("shows home button when no home location exists", async () => {
    api.list.mockResolvedValue([work]);
    renderPanel();
    await screen.findByText("\u05e2\u05d1\u05d5\u05d3\u05d4");
    expect(screen.getByRole("button", { name: `+ ${t.home}` })).toBeInTheDocument();
  });

  it("shows delete confirmation dialog", async () => {
    renderPanel();
    const user = userEvent.setup();
    await screen.findByText("\u05d1\u05d9\u05ea");
    const deleteBtns = screen.getAllByRole("button", { name: t.deletePlace });
    await user.click(deleteBtns[0]);
    expect(screen.getByRole("button", { name: t.confirmDelete })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: t.cancel })).toBeInTheDocument();
  });

  it("calls remove API when delete is confirmed", async () => {
    api.remove.mockResolvedValue(undefined);
    api.list.mockResolvedValueOnce([home, work]).mockResolvedValueOnce([work]);
    renderPanel();
    const user = userEvent.setup();
    await screen.findByText("\u05d1\u05d9\u05ea");
    const deleteBtns = screen.getAllByRole("button", { name: t.deletePlace });
    await user.click(deleteBtns[0]);
    await user.click(screen.getByRole("button", { name: t.confirmDelete }));
    await waitFor(() => expect(api.remove).toHaveBeenCalledWith("sl1"));
  });

  it("shows empty state when no locations", async () => {
    api.list.mockResolvedValue([]);
    renderPanel();
    await waitFor(() => expect(screen.getByRole("button", { name: `+ ${t.home}` })).toBeInTheDocument());
    expect(screen.getByRole("button", { name: `+ ${t.work}` })).toBeInTheDocument();
  });
});
