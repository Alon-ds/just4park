import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";

vi.mock("../api/services", () => ({
  assistantApi: { query: vi.fn() },
}));
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual<typeof import("react-router-dom")>("react-router-dom");
  return { ...actual, useNavigate: () => vi.fn() };
});

import { ChatPage } from "./ChatPage";

describe("ChatPage", () => {
  it("renders heading and chat window", () => {
    render(
      <MemoryRouter>
        <ChatPage />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { name: he.chat.title })).toBeInTheDocument();
    expect(screen.getByRole("log")).toBeInTheDocument();
    expect(screen.getByText(he.chat.welcome)).toBeInTheDocument();
  });
});
