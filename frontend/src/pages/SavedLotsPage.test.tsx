import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import { navigateUrl } from "../lib/places";
import { SavedLotsPage } from "./SavedLotsPage";

const list = vi.fn();
const remove = vi.fn();
vi.mock("../api/services", () => ({
  savedLotsApi: { list: () => list(), remove: (id: string) => remove(id) },
}));

const lot = (id: string, name: string, address: string | null = null) => ({
  lot_id: id, name, lat: 32.07, lon: 34.78, address, city: "tel_aviv", saved_at: "2026-12-01T00:00:00Z",
});

function renderPage() {
  return render(<MemoryRouter><SavedLotsPage /></MemoryRouter>);
}

describe("SavedLotsPage", () => {
  beforeEach(() => {
    list.mockReset().mockResolvedValue([]);
    remove.mockReset().mockResolvedValue(undefined);
  });

  it("lists the saved lots with a navigation link", async () => {
    list.mockResolvedValue([lot("a", "Lot A", "Street 1"), lot("b", "Lot B")]);
    renderPage();
    const cards = await screen.findAllByTestId("saved-lot");
    expect(cards).toHaveLength(2);
    expect(within(cards[0]).getByText("Lot A")).toBeInTheDocument();
    expect(within(cards[0]).getByText("Street 1")).toBeInTheDocument();
    expect(within(cards[0]).getByRole("link", { name: he.lot.navigateLot })).toHaveAttribute("href", navigateUrl(32.07, 34.78));
  });

  it("says when there is nothing saved and links back to the search", async () => {
    renderPage();
    expect(await screen.findByText(he.favorites.empty)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: he.favorites.searchAgain })).toHaveAttribute("href", "/");
  });

  it("removes a lot from the list", async () => {
    list.mockResolvedValue([lot("a", "Lot A"), lot("b", "Lot B")]);
    const user = userEvent.setup();
    renderPage();
    const cards = await screen.findAllByTestId("saved-lot");
    await user.click(within(cards[0]).getByRole("button", { name: he.lot.removeFavorite }));
    expect(remove).toHaveBeenCalledWith("a");
    await waitFor(() => expect(screen.getAllByTestId("saved-lot")).toHaveLength(1));
    expect(screen.queryByText("Lot A")).not.toBeInTheDocument();
  });

  it("keeps the lot and says so when removing fails", async () => {
    list.mockResolvedValue([lot("a", "Lot A")]);
    remove.mockRejectedValue(new Error("offline"));
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: he.lot.removeFavorite }));
    expect(await screen.findByText(he.favorites.removeFailed)).toBeInTheDocument();
    expect(screen.getByText("Lot A")).toBeInTheDocument();
  });

  it("shows an error with a retry when the list cannot be loaded", async () => {
    list.mockRejectedValueOnce(new Error("down")).mockResolvedValue([lot("a", "Lot A")]);
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByText(he.favorites.loadFailed)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: he.common.retry }));
    expect(await screen.findByText("Lot A")).toBeInTheDocument();
    expect(screen.queryByText(he.favorites.loadFailed)).not.toBeInTheDocument();
  });
});
