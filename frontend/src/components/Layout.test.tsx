import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";

vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  getToken: () => "tok",
  setToken: vi.fn(),
  setUnauthorizedHandler: vi.fn(),
}));
vi.mock("../api/services", () => ({
  usersApi: { me: () => Promise.resolve({ id: "u1", email: "a@b.com", roles: ["driver"] }) },
}));

import { AuthProvider } from "../auth/AuthProvider";
import { Layout } from "./Layout";

function renderLayout() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <Layout />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("Layout", () => {
  it("renders skip-to-main link targeting #main-content", async () => {
    renderLayout();
    const skip = await screen.findByText(he.a11y.skipToMain);
    expect(skip).toBeInTheDocument();
    expect(skip.getAttribute("href")).toBe("#main-content");
  });

  it("renders main element with correct id", async () => {
    renderLayout();
    await screen.findByText(he.a11y.skipToMain);
    expect(document.getElementById("main-content")).toBeInTheDocument();
    expect(document.getElementById("main-content")?.tagName).toBe("MAIN");
  });

  it("renders navigation links", async () => {
    renderLayout();
    const primary = await screen.findByRole("navigation", { name: "ראשי" });
    expect(within(primary).getByText(he.nav.search)).toBeInTheDocument();
    expect(within(primary).getByText(he.nav.bookings)).toBeInTheDocument();
    expect(within(primary).getByText(he.nav.appeals)).toBeInTheDocument();
    expect(screen.queryByText(he.nav.routines)).not.toBeInTheDocument();
    expect(screen.queryByText(he.nav.chat)).not.toBeInTheDocument();
    const mobile = screen.getByRole("navigation", { name: "ניווט מהיר" });
    expect(within(mobile).getByText(he.nav.search)).toBeInTheDocument();
    expect(within(mobile).getByText(he.nav.appeals)).toBeInTheDocument();
    expect(within(mobile).getByText("פרופיל")).toBeInTheDocument();
  });
});

describe("Layout navigation label", () => {
  it("is decoded text, not literal escape sequences", async () => {
    renderLayout();
    const nav = await screen.findByRole("navigation", { name: "ראשי" });
    expect(nav.getAttribute("aria-label")).toBe("\u05e8\u05d0\u05e9\u05d9");
  });
});
