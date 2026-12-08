import { render, screen } from "@testing-library/react";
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
    expect(await screen.findByText(he.nav.search)).toBeInTheDocument();
    expect(screen.getByText(he.nav.bookings)).toBeInTheDocument();
    expect(screen.getByText(he.nav.routines)).toBeInTheDocument();
    expect(screen.getByText(he.nav.chat)).toBeInTheDocument();
    expect(screen.getByText(he.nav.appeals)).toBeInTheDocument();
  });
});

describe("Layout navigation label", () => {
  it("is decoded text, not literal escape sequences", async () => {
    renderLayout();
    const nav = await screen.findByRole("navigation");
    expect(nav.getAttribute("aria-label")).toBe("\u05e8\u05d0\u05e9\u05d9");
  });
});
