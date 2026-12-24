import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { voiceHe } from "../lib/voice";
import { VoiceSearchPanel } from "./VoiceSearchPanel";

const transcribe = vi.hoisted(() => vi.fn());
const interpret = vi.hoisted(() => vi.fn());
const resolve = vi.hoisted(() => vi.fn());
vi.mock("../api/services", () => ({ voiceApi: { transcribe: (...a: unknown[]) => transcribe(...a), interpret: (...a: unknown[]) => interpret(...a), resolve: (...a: unknown[]) => resolve(...a) } }));
vi.mock("./VoiceSearchButton", () => ({
  VoiceSearchButton: ({ onRecordingComplete }: { onRecordingComplete: (b: Blob) => void }) => (
    <button type="button" onClick={() => onRecordingComplete(new Blob(["a"]))}>mic</button>
  ),
}));

const spoken = vi.hoisted(() => vi.fn());
vi.mock("../lib/voiceSpeech", () => ({
  speak: (text: string, onEnd?: () => void) => { spoken(text); onEnd?.(); return true; },
  stopSpeaking: vi.fn(),
}));

const reply = (transcript: string) => ({ request_id: "r", transcript, language: "he-IL" });

describe("VoiceSearchPanel", () => {
  beforeEach(() => { transcribe.mockReset(); interpret.mockReset(); interpret.mockRejectedValue(new Error("off")); resolve.mockReset(); resolve.mockRejectedValue(new Error("503")); });

  it("confirms a detected destination exactly once with validated coordinates", async () => {
    transcribe.mockResolvedValue(reply("חניה ליד שרונה"));
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={onConfirm} />);
    await user.click(screen.getByText("mic"));
    await user.click(await screen.findByRole("button", { name: voiceHe.confirmSearch }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onConfirm).toHaveBeenCalledWith({ name: "שרונה", lat: 32.0719, lon: 34.7872 }, undefined);
    expect(screen.queryByLabelText(voiceHe.transcriptLabel)).not.toBeInTheDocument();
  });

  it("repeating a recording replaces the previous transcript", async () => {
    transcribe.mockResolvedValueOnce(reply("חניה ליד שרונה")).mockResolvedValueOnce(reply("חניה ליד כיכר רבין"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    expect(await screen.findByDisplayValue("חניה ליד שרונה")).toBeInTheDocument();
    await user.click(screen.getByText("mic"));
    expect(await screen.findByDisplayValue("חניה ליד כיכר רבין")).toBeInTheDocument();
    expect(screen.queryByDisplayValue("חניה ליד שרונה")).not.toBeInTheDocument();
  });

  it("ignores a slow response from an earlier recording", async () => {
    let resolveFirst!: (v: unknown) => void;
    transcribe
      .mockReturnValueOnce(new Promise((r) => { resolveFirst = r; }))
      .mockResolvedValueOnce(reply("חניה ליד כיכר רבין"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    await user.click(screen.getByText("mic"));
    expect(await screen.findByDisplayValue("חניה ליד כיכר רבין")).toBeInTheDocument();
    resolveFirst(reply("חניה ליד שרונה"));
    await waitFor(() => expect(screen.queryByDisplayValue("חניה ליד שרונה")).not.toBeInTheDocument());
  });

  it("lets the user pick a candidate for an ambiguous destination", async () => {
    transcribe.mockResolvedValue(reply("חניה ליד תל אביב"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    expect(await screen.findByText(voiceHe.chooseDestination)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "נמל תל אביב" }));
    expect(await screen.findByRole("button", { name: voiceHe.confirmSearch })).toBeInTheDocument();
  });

  it("rejects unsupported commands without offering a search", async () => {
    transcribe.mockResolvedValue(reply("בטל חניה ליד שרונה"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    expect(await screen.findByText(voiceHe.unsupportedCommand)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: voiceHe.confirmSearch })).not.toBeInTheDocument();
  });

  it("hands-free: says the destination, then a spoken yes confirms it", async () => {
    transcribe.mockResolvedValueOnce(reply("חניה ליד שרונה")).mockResolvedValueOnce(reply("כן"));
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={onConfirm} />);
    await user.click(screen.getByLabelText(voiceHe.handsFree));
    await user.click(screen.getByText("mic"));
    await waitFor(() => expect(spoken).toHaveBeenCalledWith(voiceHe.detected("שרונה")));
    expect(onConfirm).not.toHaveBeenCalled();
    await user.click(screen.getByText("mic"));
    await waitFor(() => expect(onConfirm).toHaveBeenCalledWith({ name: "שרונה", lat: 32.0719, lon: 34.7872 }, undefined));
  });

  it("hands-free: a spoken no cancels without searching", async () => {
    transcribe.mockResolvedValueOnce(reply("חניה ליד שרונה")).mockResolvedValueOnce(reply("לא"));
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={onConfirm} />);
    await user.click(screen.getByLabelText(voiceHe.handsFree));
    await user.click(screen.getByText("mic"));
    await screen.findByDisplayValue("חניה ליד שרונה");
    await user.click(screen.getByText("mic"));
    await waitFor(() => expect(spoken).toHaveBeenCalledWith(voiceHe.askAgain));
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("uses the language model for free-form speech but still validates the place", async () => {
    transcribe.mockResolvedValue(reply("אני צריך מקום לאוטו ליד שרונה"));
    interpret.mockResolvedValue({ intent: "search_parking", destination_text: "שרונה", reason: null, follow_up: null });
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await userEvent.setup().click(screen.getByText("mic"));
    expect(await screen.findByText(voiceHe.detected("שרונה"))).toBeInTheDocument();
  });

  it("passes the model's private-only and duration preferences on confirm", async () => {
    transcribe.mockResolvedValue(reply("אני צריך מקום לאוטו ליד שרונה לשלוש שעות"));
    interpret.mockResolvedValue({
      intent: "search_parking", destination_text: "שרונה", reason: null, follow_up: null,
      filters: ["private"], duration_minutes: 180, max_price_per_hour: 15,
    });
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={onConfirm} />);
    await user.click(screen.getByText("mic"));
    await user.click(await screen.findByRole("button", { name: voiceHe.confirmSearch }));
    expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ name: "שרונה" }), { privateOnly: true, durationMinutes: 180, maxPricePerHour: 15 });
  });

  it("ignores a model answer that names an unknown place", async () => {
    transcribe.mockResolvedValue(reply("אני צריך מקום לאוטו ליד הירח"));
    interpret.mockResolvedValue({ intent: "search_parking", destination_text: "הירח", reason: null, follow_up: null });
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await userEvent.setup().click(screen.getByText("mic"));
    await screen.findByDisplayValue("חניה ליד הירח");
    expect(screen.queryByRole("button", { name: voiceHe.confirmSearch })).not.toBeInTheDocument();
  });

  const base = { request_id: "r", distance_to_landmark_m: null, confidence: "high", candidates: [], spoken_as: null, source: null, label: null, latitude: null, longitude: null };

  it("falls back to resolver when local match fails", async () => {
    transcribe.mockResolvedValue(reply("חניה ברחוב בוגרשוב"));
    resolve.mockResolvedValue({ ...base, status: "resolved", source: "snapped", label: "כיכר דיזנגוף", latitude: 32.0777, longitude: 34.7745, spoken_as: "רחוב בוגרשוב" });
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={onConfirm} />);
    await user.click(screen.getByText("mic"));
    expect(await screen.findByText(voiceHe.detected("כיכר דיזנגוף"))).toBeInTheDocument();
    expect(screen.getByText(voiceHe.snapped("רחוב בוגרשוב", "כיכר דיזנגוף"))).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: voiceHe.confirmSearch }));
    expect(onConfirm).toHaveBeenCalledWith({ name: "כיכר דיזנגוף", lat: 32.0777, lon: 34.7745 }, undefined);
  });

  it("ambiguous resolution shows candidate buttons", async () => {
    transcribe.mockResolvedValue(reply("חניה ברחוב בוגרשוב"));
    resolve.mockResolvedValue({ ...base, status: "ambiguous", candidates: [{ label: "בוגרשוב, תל אביב", latitude: 32.07, longitude: 34.77 }, { label: "בוגרשוב, חיפה", latitude: 32.8, longitude: 34.99 }] });
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={onConfirm} />);
    await user.click(screen.getByText("mic"));
    expect(await screen.findByText(voiceHe.pickOne)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "בוגרשוב, תל אביב" }));
    expect(onConfirm).toHaveBeenCalledWith({ name: "בוגרשוב, תל אביב", lat: 32.07, lon: 34.77 }, undefined);
  });

  it("out of area shows message and no search", async () => {
    transcribe.mockResolvedValue(reply("חניה ברחוב בוגרשוב"));
    resolve.mockResolvedValue({ ...base, status: "out_of_area" });
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={onConfirm} />);
    await user.click(screen.getByText("mic"));
    expect(await screen.findByText(voiceHe.outOfArea)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: voiceHe.confirmSearch })).not.toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("resolver unavailable keeps the manual flow", async () => {
    transcribe.mockResolvedValue(reply("חניה ברחוב בוגרשוב"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    expect(await screen.findByText(new RegExp(voiceHe.notUnderstood))).toBeInTheDocument();
    expect(resolve).toHaveBeenCalled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("does not call the resolver when the local match succeeds", async () => {
    transcribe.mockResolvedValue(reply("חניה ליד שרונה"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    await screen.findByRole("button", { name: voiceHe.confirmSearch });
    expect(resolve).not.toHaveBeenCalled();
  });

  it("does not call the resolver for blocked words with an unknown destination", async () => {
    transcribe.mockResolvedValue(reply("בטל חניה ליד בוגרשוב"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    await screen.findByText(voiceHe.unsupportedCommand);
    expect(resolve).not.toHaveBeenCalled();
  });

  it("editing the transcript drops a shown resolution and falls back to the local parse", async () => {
    transcribe.mockResolvedValue(reply("חניה ברחוב בוגרשוב"));
    resolve.mockResolvedValue({ ...base, status: "resolved", source: "snapped", label: "כיכר דיזנגוף", latitude: 32.0777, longitude: 34.7745, spoken_as: "רחוב בוגרשוב" });
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={onConfirm} />);
    await user.click(screen.getByText("mic"));
    await screen.findByText(voiceHe.snapped("רחוב בוגרשוב", "כיכר דיזנגוף"));
    const input = screen.getByLabelText(voiceHe.transcriptLabel);
    await user.clear(input);
    await user.type(input, "חניה ליד שרונה");
    expect(screen.queryByText(voiceHe.snapped("רחוב בוגרשוב", "כיכר דיזנגוף"))).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: voiceHe.confirmSearch }));
    expect(onConfirm).toHaveBeenCalledWith({ name: "שרונה", lat: 32.0719, lon: 34.7872 }, undefined);
  });

  it("a spoken yes after an out-of-area result confirms nothing", async () => {
    transcribe.mockResolvedValueOnce(reply("חניה ליד שרונה")).mockResolvedValueOnce(reply("חניה ברחוב בוגרשוב")).mockResolvedValueOnce(reply("כן"));
    resolve.mockResolvedValue({ ...base, status: "out_of_area" });
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={onConfirm} />);
    await user.click(screen.getByLabelText(voiceHe.handsFree));
    await user.click(screen.getByText("mic"));
    await screen.findByRole("button", { name: voiceHe.confirmSearch });
    await user.click(screen.getByText("mic"));
    await screen.findByText(voiceHe.outOfArea);
    await user.click(screen.getByText("mic"));
    await waitFor(() => expect(transcribe).toHaveBeenCalledTimes(3));
    expect(onConfirm).not.toHaveBeenCalled();
  });
});
