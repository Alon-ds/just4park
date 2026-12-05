import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AxiosError, AxiosHeaders } from "axios";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import { ChatWindow } from "./ChatWindow";

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual<typeof import("react-router-dom")>("react-router-dom");
  return { ...actual, useNavigate: () => mockNavigate };
});

vi.mock("../api/services", () => ({
  assistantApi: {
    query: vi.fn(),
  },
}));

import { assistantApi } from "../api/services";

function renderChat() {
  return render(
    <MemoryRouter>
      <ChatWindow />
    </MemoryRouter>,
  );
}

const baseResponse = {
  conversation_id: "conv-1",
  sources: [] as string[],
  tool_calls: [] as string[],
  pending_action: null,
  trace_id: "trace-1",
};

describe("ChatWindow", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows welcome message when empty", () => {
    renderChat();
    expect(screen.getByText(he.chat.welcome)).toBeInTheDocument();
  });

  it("disables send button when input is empty", () => {
    renderChat();
    expect(screen.getByRole("button", { name: he.chat.send })).toBeDisabled();
  });

  it("shows character count while typing", () => {
    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "abc" } });
    expect(screen.getByText(/3\/2000/)).toBeInTheDocument();
  });

  it("renders assistant response in the same conversation", async () => {
    vi.mocked(assistantApi.query).mockResolvedValueOnce({
      ...baseResponse,
      response: "\u05d7\u05e0\u05d9\u05d4 \u05d6\u05de\u05d9\u05e0\u05d4",
    });

    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "\u05d4\u05d9\u05db\u05df \u05dc\u05d7\u05e0\u05d5\u05ea?" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(screen.getByText("\u05d7\u05e0\u05d9\u05d4 \u05d6\u05de\u05d9\u05e0\u05d4")).toBeInTheDocument();
    });
  });

  it("shows thinking indicator while waiting", async () => {
    let resolve!: (v: unknown) => void;
    vi.mocked(assistantApi.query).mockReturnValueOnce(new Promise<never>((r) => { resolve = r as (v: unknown) => void; }));

    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "test" } });
    fireEvent.submit(input.closest("form")!);

    expect(screen.getByText(he.chat.thinking)).toBeInTheDocument();

    resolve({ ...baseResponse, response: "done" });
    await waitFor(() => {
      expect(screen.queryByText(he.chat.thinking)).not.toBeInTheDocument();
    });
  });

  it("displays tool call chips", async () => {
    vi.mocked(assistantApi.query).mockResolvedValueOnce({
      ...baseResponse,
      response: "\u05de\u05e6\u05d0\u05ea\u05d9 \u05d7\u05e0\u05d9\u05d4",
      tool_calls: ["search_parking", "get_tariff_rules"],
    });

    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "q" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(screen.getByText(he.chat.toolNames.search_parking)).toBeInTheDocument();
      expect(screen.getByText(he.chat.toolNames.get_tariff_rules)).toBeInTheDocument();
    });
  });

  it("displays source chips", async () => {
    vi.mocked(assistantApi.query).mockResolvedValueOnce({
      ...baseResponse,
      response: "info",
      sources: ["tariffs.md", "rules.md"],
    });

    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "q" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(screen.getByText("tariffs.md")).toBeInTheDocument();
      expect(screen.getByText("rules.md")).toBeInTheDocument();
    });
  });

  it("shows error message on API failure", async () => {
    vi.mocked(assistantApi.query).mockRejectedValueOnce(new Error("Network error"));

    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "q" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(screen.getByText(he.common.genericError)).toBeInTheDocument();
    });
  });

  it("shows unavailable message with search link on AI_UNAVAILABLE", async () => {
    const err = AxiosError.from(new Error("fail"), "ERR_BAD_RESPONSE", undefined, undefined, {
      status: 503,
      statusText: "Service Unavailable",
      headers: {},
      config: { headers: new AxiosHeaders() },
      data: { error: { code: "AI_UNAVAILABLE", message: "unavailable" } },
    } as never);
    vi.mocked(assistantApi.query).mockRejectedValueOnce(err);

    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "q" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(screen.getByText(he.chat.unavailable)).toBeInTheDocument();
      expect(screen.getByText(he.chat.useSearch)).toBeInTheDocument();
    });
  });

  it("shows confirm booking button for pending confirm_booking action", async () => {
    vi.mocked(assistantApi.query).mockResolvedValueOnce({
      ...baseResponse,
      response: "\u05de\u05e6\u05d0\u05ea\u05d9 \u05d7\u05e0\u05d9\u05d4",
      pending_action: { type: "confirm_booking", quote_id: "q123" },
    });

    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "q" } });
    fireEvent.submit(input.closest("form")!);

    const btn = await screen.findByRole("button", { name: he.chat.confirmBooking });
    expect(btn).toBeInTheDocument();
    fireEvent.click(btn);
    expect(mockNavigate).toHaveBeenCalledWith("/book?quote=q123");
  });

  it("discards a slow response that arrives after newConversation()", async () => {
    let resolveSlowQuery!: (val: unknown) => void;
    vi.mocked(assistantApi.query).mockReturnValueOnce(
      new Promise<never>((res) => { resolveSlowQuery = res as (val: unknown) => void; }),
    );

    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "\u05e9\u05dc\u05d5\u05dd" } });
    fireEvent.submit(input.closest("form")!);
    expect(screen.getByText("\u05e9\u05dc\u05d5\u05dd")).toBeInTheDocument();

    const newConvButton = await screen.findByRole("button", { name: he.chat.newConversation });
    fireEvent.click(newConvButton);
    expect(screen.queryByText("\u05e9\u05dc\u05d5\u05dd")).toBeNull();

    resolveSlowQuery({ ...baseResponse, response: "stale" });
    await waitFor(() => {
      expect(screen.queryByText("stale")).toBeNull();
    });
  });

  it("clears input after sending", async () => {
    vi.mocked(assistantApi.query).mockResolvedValueOnce({ ...baseResponse, response: "ok" });
    renderChat();
    const input = screen.getByRole("textbox") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "hello" } });
    fireEvent.submit(input.closest("form")!);
    expect(input.value).toBe("");
    await screen.findByText("ok");
  });

  it("does not send empty or whitespace-only messages", () => {
    renderChat();
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "   " } });
    fireEvent.submit(input.closest("form")!);
    expect(assistantApi.query).not.toHaveBeenCalled();
  });
});
