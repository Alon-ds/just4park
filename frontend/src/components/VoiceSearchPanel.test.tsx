import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { voiceHe } from "../lib/voice";
import { VoiceSearchPanel } from "./VoiceSearchPanel";

const transcribe = vi.hoisted(() => vi.fn());
const interpret = vi.hoisted(() => vi.fn());
const resolve = vi.hoisted(() => vi.fn());
vi.mock("../api/services", () => ({ voiceApi: { transcribe: (...a: unknown[]) => transcribe(...a), interpret: (...a: unknown[]) => interpret(...a), resolve: (...a: unknown[]) => resolve(...a) } }));
vi.mock("./VoiceSearchButton", () => ({
  VoiceSearchButton: ({ onRecordingComplete, onRecordingStart, autoStartSignal, busyLabel }: { onRecordingComplete: (b: Blob) => void; onRecordingStart?: () => void; autoStartSignal?: number; busyLabel?: string }) => (
    <>
      <button type="button" data-listens={autoStartSignal} onClick={() => { onRecordingStart?.(); onRecordingComplete(new Blob(["a"])); }}>mic</button>
      {busyLabel && <span>{busyLabel}</span>}
    </>
  ),
}));
const locate = vi.hoisted(() => vi.fn());
vi.mock("../lib/geolocation", () => ({ getCurrentPosition: () => locate() }));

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
    expect(onConfirm).toHaveBeenCalledWith({ name: "שרונה", lat: 32.0719, lon: 34.7872 }, undefined, null);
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
    await waitFor(() => expect(onConfirm).toHaveBeenCalledWith({ name: "שרונה", lat: 32.0719, lon: 34.7872 }, undefined, null));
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
    expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ name: "שרונה" }), { privateOnly: true, durationMinutes: 180, maxPricePerHour: 15 }, null);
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
    expect(onConfirm).toHaveBeenCalledWith({ name: "כיכר דיזנגוף", lat: 32.0777, lon: 34.7745 }, undefined, null);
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
    expect(onConfirm).toHaveBeenCalledWith({ name: "בוגרשוב, תל אביב", lat: 32.07, lon: 34.77 }, undefined, null);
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
    expect(onConfirm).toHaveBeenCalledWith({ name: "שרונה", lat: 32.0719, lon: 34.7872 }, undefined, null);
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

describe("VoiceSearchPanel stages", () => {
  beforeEach(() => { transcribe.mockReset(); interpret.mockReset(); interpret.mockRejectedValue(new Error("off")); resolve.mockReset(); resolve.mockRejectedValue(new Error("503")); });

  it("shows the transcribing stage, and a cancel hides it and drops a late answer", async () => {
    let finish!: (v: unknown) => void;
    transcribe.mockReturnValue(new Promise((r) => { finish = r; }));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    expect(await screen.findByText(voiceHe.transcribing)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: voiceHe.cancelProcessing }));
    expect(screen.queryByText(voiceHe.transcribing)).not.toBeInTheDocument();
    finish(reply("חניה ליד שרונה"));
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByDisplayValue("חניה ליד שרונה")).not.toBeInTheDocument();
    expect(screen.queryByText(voiceHe.transcribing)).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("a failed transcription shows an alert; retry reuses the same recording", async () => {
    transcribe.mockRejectedValueOnce(new Error("503")).mockResolvedValueOnce(reply("חניה ליד שרונה"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    expect(await screen.findByRole("alert")).toHaveTextContent(voiceHe.transcriptionFailed);
    await user.click(screen.getByRole("button", { name: voiceHe.retry }));
    expect(await screen.findByDisplayValue("חניה ליד שרונה")).toBeInTheDocument();
    expect(transcribe).toHaveBeenCalledTimes(2);
    expect(transcribe.mock.calls[1][0]).toBe(transcribe.mock.calls[0][0]);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("pressing the microphone after a failure clears the message", async () => {
    transcribe.mockRejectedValueOnce(new Error("503")).mockReturnValue(new Promise(() => undefined));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    await screen.findByRole("alert");
    await user.click(screen.getByText("mic"));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows no error when only the model is unavailable", async () => {
    transcribe.mockResolvedValue(reply("חניה ליד שרונה"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    await screen.findByDisplayValue("חניה ליד שרונה");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("type instead opens an empty transcript field", async () => {
    transcribe.mockRejectedValue(new Error("503"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel onConfirmDestination={vi.fn()} />);
    await user.click(screen.getByText("mic"));
    await user.click(await screen.findByRole("button", { name: voiceHe.typeInstead }));
    const field = screen.getByLabelText(voiceHe.transcriptLabel);
    expect(field).toHaveValue("");
    expect(field).toHaveFocus();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByText(new RegExp(voiceHe.notUnderstood))).not.toBeInTheDocument();
  });
});

describe("VoiceSearchPanel automatic search", () => {
  const position = { lat: 32.0853, lon: 34.7818, accuracyM: 20, timestamp: 1 };
  const resolved = { request_id: "r", distance_to_landmark_m: null, candidates: [], spoken_as: null, status: "resolved", source: "geocoded", confidence: "high", confirm_recommended: false, label: "רחוב בוגרשוב", latitude: 32.0769, longitude: 34.7698 };
  const near = { lat: position.lat, lon: position.lon };
  // Something the search cannot honour is one of the few things that still need a question.
  const hearUnsupported = () => {
    transcribe.mockResolvedValue(reply("חניה נגישה ליד שרונה"));
    interpret.mockResolvedValue({ intent: "search_parking", confidence: "high", destination_text: "שרונה", reason: null, follow_up: null, filters: ["accessible"] });
  };
  beforeEach(() => {
    transcribe.mockReset(); spoken.mockReset();
    interpret.mockReset().mockRejectedValue(new Error("off"));
    resolve.mockReset().mockRejectedValue(new Error("503"));
    locate.mockReset().mockResolvedValue(position);
  });

  async function record(onConfirm = vi.fn(), props = {}) {
    const user = userEvent.setup();
    const view = render(<VoiceSearchPanel autoSearch onConfirmDestination={onConfirm} {...props} />);
    await user.click(screen.getByText("mic"));
    return { user, onConfirm, view };
  }

  it("searches without a confirmation and hands over the position asked for when recording started", async () => {
    transcribe.mockResolvedValue(reply("תמצא לי חניה בשרונה"));
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
    expect(onConfirm.mock.calls[0].slice(0, 2)).toEqual([{ name: "שרונה", lat: 32.0719, lon: 34.7872 }, undefined]);
    await expect(onConfirm.mock.calls[0][2]).resolves.toEqual(position);
    expect(locate).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: voiceHe.confirmSearch })).not.toBeInTheDocument();
    expect(interpret).not.toHaveBeenCalled();
  });

  it("does not touch the location before the microphone is pressed", () => {
    render(<VoiceSearchPanel autoSearch onConfirmDestination={vi.fn()} />);
    expect(locate).not.toHaveBeenCalled();
  });

  it("understands a driving phrase through the language model", async () => {
    transcribe.mockResolvedValue(reply("אני רוצה להגיע לכיכר דיזנגוף"));
    interpret.mockResolvedValue({ intent: "search_parking", confidence: "high", destination_text: "כיכר דיזנגוף", reason: null, follow_up: null });
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ name: "כיכר דיזנגוף" }), {}, expect.any(Promise)));
  });

  it("searches a whole driving sentence to a known place without the model", async () => {
    transcribe.mockResolvedValue(reply("אני נוסע לכיכר דיזנגוף"));
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ name: "כיכר דיזנגוף" }), undefined, expect.any(Promise)));
    expect(interpret).not.toHaveBeenCalled();
  });

  it("hands over null when the location is denied", async () => {
    locate.mockRejectedValue({ kind: "permission_denied", message: "" });
    transcribe.mockResolvedValue(reply("חניה ליד שרונה"));
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalled());
    await expect(onConfirm.mock.calls[0][2]).resolves.toBeNull();
  });

  it.each([
    ["low confidence", { confidence: "low" }],
    ["a requested confirmation", { confidence: "medium", needs_confirmation: true }],
  ])("searches at once when the model heard a destination with %s", async (_name, extra) => {
    transcribe.mockResolvedValue(reply("אולי לשרונה או משהו"));
    interpret.mockResolvedValue({ intent: "search_parking", destination_text: "שרונה", reason: null, follow_up: null, ...extra });
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
    expect(onConfirm.mock.calls[0][0]).toMatchObject({ name: "שרונה" });
    expect(screen.queryByRole("button", { name: voiceHe.confirmSearch })).not.toBeInTheDocument();
  });

  it("asks when the model is unavailable and a word outside the destination may be another city", async () => {
    transcribe.mockResolvedValue(reply("חניה בחולון ליד עזריאלי"));
    const { onConfirm } = await record();
    expect(await screen.findByRole("button", { name: voiceHe.confirmSearch })).toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("asks about a place in Tel Aviv when the server put back the city that the model left out", async () => {
    transcribe.mockResolvedValue(reply("חניה בחולון ליד עזריאלי"));
    interpret.mockResolvedValue({ intent: "search_parking", confidence: "low", needs_confirmation: true, destination_text: "עזריאלי חולון", reason: null, follow_up: null });
    resolve.mockResolvedValue({ ...resolved, confidence: "low", confirm_recommended: true, label: "מרכז עזריאלי, תל אביב - יפו" });
    const { onConfirm } = await record();
    expect(await screen.findByRole("button", { name: voiceHe.confirmSearch })).toBeInTheDocument();
    expect(resolve).toHaveBeenCalledWith("עזריאלי חולון", expect.any(AbortSignal), near);
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("a confirmed search uses the position from the original recording", async () => {
    hearUnsupported();
    const { user, onConfirm } = await record();
    await user.click(await screen.findByRole("button", { name: voiceHe.confirmSearch }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    await expect(onConfirm.mock.calls[0][2]).resolves.toEqual(position);
    expect(locate).toHaveBeenCalledTimes(1);
  });

  it("asks when the model answered that this is not a search", async () => {
    transcribe.mockResolvedValue(reply("אתמול לא מצאתי חניה ליד שרונה"));
    interpret.mockResolvedValue({ intent: "unsupported", confidence: "high", destination_text: null, reason: null, follow_up: null });
    const { onConfirm } = await record();
    expect(await screen.findByRole("button", { name: voiceHe.confirmSearch })).toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("does nothing when the server blocked the request, also with a known place in it", async () => {
    transcribe.mockResolvedValue(reply("תסדר לי את הקנס וחניה ליד שרונה"));
    interpret.mockResolvedValue({ intent: "unsupported", confidence: "low", destination_text: null, reason: "blocked_action", follow_up: null });
    const { onConfirm } = await record();
    expect(await screen.findByText(voiceHe.unsupportedCommand)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: voiceHe.confirmSearch })).not.toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();
    expect(resolve).not.toHaveBeenCalled();
  });

  it.each([
    ["חניה נגישה ליד שרונה", voiceHe.filterIgnored.accessible],
    ["חניה לנכים ליד שרונה", voiceHe.filterIgnored.accessible],
    ["חניון מקורה ליד שרונה", voiceHe.filterIgnored.covered],
    ["חניה עם טעינה לרכב חשמלי ליד שרונה", voiceHe.filterIgnored.ev],
  ])("asks about an unsupported need also when the model is unavailable: %s", async (text, note) => {
    transcribe.mockResolvedValue(reply(text));
    const { onConfirm } = await record();
    expect(await screen.findByText(note)).toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("only suggests a landmark that shares part of the name when the resolver is unavailable", async () => {
    transcribe.mockResolvedValue(reply("חניה ליד עזריאלי חולון"));
    const { onConfirm } = await record();
    expect(await screen.findByRole("button", { name: "מרכז עזריאלי" })).toBeInTheDocument();
    expect(resolve).toHaveBeenCalledWith("עזריאלי חולון", expect.any(AbortSignal), near);
    expect(screen.queryByRole("button", { name: voiceHe.confirmSearch })).not.toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it.each(["גורדון 12 תל אביב", "לוינסקי 40", "הברזל 5"])("resolves the address %s instead of offering the landmark", async (address) => {
    transcribe.mockResolvedValue(reply(`חניה ליד ${address}`));
    resolve.mockResolvedValue({ ...resolved, label: address, latitude: 32.08242, longitude: 34.76967 });
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
    expect(resolve).toHaveBeenCalledWith(address, expect.any(AbortSignal), near);
    expect(onConfirm.mock.calls[0][0]).toEqual({ name: address, lat: 32.08242, lon: 34.76967 });
  });

  describe("a new destination together with words of a follow-up", () => {
    const heard = { intent: "search_parking", confidence: "high", destination_text: "כיכר דיזנגוף", reason: null, follow_up: null };

    it.each([
      ["אני נוסע לכיכר דיזנגוף תמצא לי חניה פרטית", ["private"], { privateOnly: true }],
      ["אני נוסע לכיכר דיזנגוף תמצא לי את החניה הכי זולה", [], { sortBy: "price" }],
      ["אני נוסע לכיכר דיזנגוף כמה עולה שם חניה", [], {}],
      ["take me to Dizengoff Square", [], {}],
    ])("searches there: %s", async (text, filters, prefs) => {
      transcribe.mockResolvedValue(reply(text));
      interpret.mockResolvedValue({ ...heard, filters });
      const onFollowUp = vi.fn();
      const { onConfirm } = await record(vi.fn(), { followUpEnabled: true, onFollowUp });
      await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
      expect(onConfirm.mock.calls[0].slice(0, 2)).toEqual([expect.objectContaining({ name: "כיכר דיזנגוף" }), prefs]);
      expect(onFollowUp).not.toHaveBeenCalled();
    });

    it("takes the sort order from the model too", async () => {
      transcribe.mockResolvedValue(reply("אני נוסע לכיכר דיזנגוף ולא רוצה ללכת הרבה"));
      interpret.mockResolvedValue({ ...heard, follow_up: "closer" });
      const { onConfirm } = await record();
      await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
      expect(onConfirm.mock.calls[0][1]).toEqual({ sortBy: "distance" });
    });

    it("searches a known place with the sort order when the model is unavailable", async () => {
      transcribe.mockResolvedValue(reply("חניה הכי זולה ליד שרונה"));
      const { onConfirm } = await record();
      await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
      expect(onConfirm.mock.calls[0].slice(0, 2)).toEqual([expect.objectContaining({ name: "שרונה" }), { sortBy: "price" }]);
    });

    it.each(["אני נוסע לכיכר דיזנגוף תמצא לי חניה פרטית", "תמצא לי חניה פרטית בחולון"])(
      "never acts on the old results when the model is unavailable: %s", async (text) => {
        transcribe.mockResolvedValue(reply(text));
        const onFollowUp = vi.fn();
        const { onConfirm } = await record(vi.fn(), { followUpEnabled: true, onFollowUp });
        await waitFor(() => expect(onConfirm.mock.calls.length > 0 || screen.queryByLabelText(voiceHe.transcriptLabel)).toBeTruthy());
        expect(onFollowUp).not.toHaveBeenCalled();
      });

    it("still acts on them when the model found no place in the unfamiliar words", async () => {
      transcribe.mockResolvedValue(reply("תראה לי פשוט חניונים פרטיים"));
      interpret.mockResolvedValue({ ...heard, destination_text: null, filters: ["private"], needs_confirmation: true });
      const onFollowUp = vi.fn(() => ({ message: "ok" }));
      await record(vi.fn(), { followUpEnabled: true, onFollowUp });
      await waitFor(() => expect(onFollowUp).toHaveBeenCalledWith("show_private"));
    });

    it("does not need the model for a plain follow-up", async () => {
      transcribe.mockResolvedValue(reply("תראה לי חניונים פרטיים"));
      const onFollowUp = vi.fn(() => ({ message: "ok" }));
      await record(vi.fn(), { followUpEnabled: true, onFollowUp });
      await waitFor(() => expect(onFollowUp).toHaveBeenCalledWith("show_private"));
      expect(interpret).not.toHaveBeenCalled();
    });
  });

  describe("needs beyond the destination", () => {
    const heard = { intent: "search_parking", confidence: "high", destination_text: "שרונה", reason: null, follow_up: null };
    beforeEach(() => {
      vi.useFakeTimers({ toFake: ["Date"] });
      vi.setSystemTime(new Date("2026-12-23T20:05:00Z"));
    });
    afterEach(() => vi.useRealTimers());

    it("hands over an arrival time that the form can show", async () => {
      transcribe.mockResolvedValue(reply("חניה ליד שרונה מחר בשמונה בבוקר"));
      interpret.mockResolvedValue({ ...heard, start_at: "2026-12-24T08:00:00+02:00" });
      const { onConfirm } = await record();
      await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
      expect(onConfirm.mock.calls[0][1]).toEqual({ arrivalAt: "2026-12-24T08:00" });
    });

    it.each([
      ["חניה ליד שרונה ביום שישי בשמונה", { start_at: "2026-12-25T08:00:00+02:00" }, voiceHe.timeIgnored],
      ["חניה נגישה ליד שרונה", { filters: ["accessible"] }, "הסינון לחניה נגישה עדיין לא נתמך"],
      ["חניה מקורה ליד שרונה", { filters: ["covered"] }, voiceHe.filterIgnored.covered],
      ["חניה עם טעינה ליד שרונה", { filters: ["ev"] }, voiceHe.filterIgnored.ev],
    ])("asks and says what will be ignored: %s", async (text, extra, note) => {
      transcribe.mockResolvedValue(reply(text));
      interpret.mockResolvedValue({ ...heard, ...extra });
      const { user, onConfirm } = await record();
      expect(await screen.findByText(note)).toBeInTheDocument();
      expect(onConfirm).not.toHaveBeenCalled();
      await user.click(screen.getByRole("button", { name: voiceHe.confirmSearch }));
      expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ name: "שרונה" }), {}, expect.any(Promise));
    });

    it("asks about a resolved street too, and says it aloud in hands-free mode", async () => {
      transcribe.mockResolvedValue(reply("חניה נגישה ברחוב בוגרשוב"));
      interpret.mockResolvedValue({ ...heard, destination_text: "רחוב בוגרשוב", filters: ["accessible", "private"] });
      resolve.mockResolvedValue(resolved);
      const user = userEvent.setup();
      const onConfirm = vi.fn();
      render(<VoiceSearchPanel autoSearch onConfirmDestination={onConfirm} />);
      await user.click(screen.getByLabelText(voiceHe.handsFree));
      await user.click(screen.getByText("mic"));
      await user.click(await screen.findByRole("button", { name: voiceHe.confirmSearch }));
      expect(spoken).toHaveBeenCalledWith(`${voiceHe.filterIgnored.accessible}. ${voiceHe.detected("רחוב בוגרשוב")}`);
      expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ name: "רחוב בוגרשוב" }), { privateOnly: true }, expect.any(Promise));
    });

    it("drops the note and the preferences when the driver rewrites the request", async () => {
      transcribe.mockResolvedValue(reply("חניה פרטית נגישה ליד שרונה"));
      interpret.mockResolvedValue({ ...heard, filters: ["accessible", "private"] });
      const { user, onConfirm } = await record();
      await screen.findByText(voiceHe.filterIgnored.accessible);
      const field = screen.getByLabelText(voiceHe.transcriptLabel);
      await user.clear(field);
      await user.type(field, "חניה ליד כיכר רבין");
      expect(screen.queryByText(voiceHe.filterIgnored.accessible)).not.toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: voiceHe.confirmSearch }));
      expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ name: "כיכר רבין" }), undefined, expect.any(Promise));
    });
  });

  it.each([[30_000, 1], [15 * 60_000, 2]])("after a question was open for %i ms the position was read %i time(s)", async (wait, reads) => {
    vi.useFakeTimers({ toFake: ["Date"] });
    try {
      const later = { ...position, lat: 32.1 };
      locate.mockReset().mockResolvedValueOnce(position).mockResolvedValue(later);
      hearUnsupported();
      const { user, onConfirm } = await record();
      const confirm = await screen.findByRole("button", { name: voiceHe.confirmSearch });
      vi.setSystemTime(Date.now() + wait);
      await user.click(confirm);
      expect(locate).toHaveBeenCalledTimes(reads);
      await expect(onConfirm.mock.calls[0][2]).resolves.toEqual(reads === 1 ? position : later);
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not fall back to an old position when a new one is not available", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    try {
      locate.mockReset().mockResolvedValueOnce(position).mockRejectedValue({ kind: "timeout", message: "" });
      hearUnsupported();
      transcribe.mockResolvedValueOnce(reply("חניה נגישה ליד שרונה")).mockResolvedValueOnce(reply("כן"));
      const { user, onConfirm } = await record();
      await screen.findByRole("button", { name: voiceHe.confirmSearch });
      vi.setSystemTime(Date.now() + 15 * 60_000);
      await user.click(screen.getByText("mic"));
      await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
      await expect(onConfirm.mock.calls[0][2]).resolves.toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps spoken preferences that the local rules do not understand", async () => {
    transcribe.mockResolvedValue(reply("חניה ליד שרונה לשלוש שעות"));
    interpret.mockResolvedValue({ intent: "search_parking", confidence: "high", destination_text: "שרונה", reason: null, follow_up: null, filters: ["private"], duration_minutes: 180 });
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ name: "שרונה" }), { privateOnly: true, durationMinutes: 180 }, expect.any(Promise)));
  });

  it("searches a street moved to a landmark at once, whatever the confidence", async () => {
    transcribe.mockResolvedValue(reply("אני רוצה חניה בבוגרשוב"));
    resolve.mockResolvedValue({ ...resolved, source: "snapped", confidence: "low", label: "כיכר דיזנגוף", spoken_as: "בוגרשוב" });
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
    expect(onConfirm.mock.calls[0][0]).toEqual({ name: "כיכר דיזנגוף", lat: 32.0769, lon: 34.7698, note: voiceHe.snapped("בוגרשוב", "כיכר דיזנגוף") });
    expect(screen.queryByRole("button", { name: voiceHe.confirmSearch })).not.toBeInTheDocument();
  });

  it.each([
    ["בוגרשוב 955", "בוגרשוב, תל אביב - יפו", true],
    ["רחוב בן יהודה", "בן גוריון, תל אביב - יפו", true],
    ["רחוב הרצל 5", "הרצל 5, תל אביב - יפו", false],
    ["ברוטשילד 10", "שדרות רוטשילד 10, תל אביב - יפו", false],
  ])("a guess for %s is searched, with a note only when it is another place", async (said, label, noted) => {
    transcribe.mockResolvedValue(reply(`חניה ליד ${said}`));
    resolve.mockResolvedValue({ ...resolved, confidence: "low", label });
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
    expect(onConfirm.mock.calls[0][0].note).toBe(noted ? voiceHe.snapped(said, label) : undefined);
  });

  it("hands over the other places of the same name", async () => {
    transcribe.mockResolvedValue(reply("חניה ברחוב הרצל 5"));
    resolve.mockResolvedValue({ ...resolved, confidence: "low", label: "הרצל 5, תל אביב - יפו", candidates: [{ label: "הרצל 5, חולון", latitude: 32.02, longitude: 34.775 }] });
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
    expect(onConfirm.mock.calls[0][0].alternatives).toEqual([{ name: "הרצל 5, חולון", lat: 32.02, lon: 34.775 }]);
  });

  it("asks when the result is in another city than the one that was named", async () => {
    transcribe.mockResolvedValue(reply("חניה בהרצל 5 גבעתיים"));
    resolve.mockResolvedValue({ ...resolved, confidence: "low", confirm_recommended: true, label: "הרצל 5, חולון" });
    const { user, onConfirm } = await record();
    expect(await screen.findByText(voiceHe.detected("הרצל 5, חולון"))).toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: voiceHe.confirmSearch }));
    expect(onConfirm).toHaveBeenCalledWith(expect.objectContaining({ name: "הרצל 5, חולון" }), undefined, expect.any(Promise));
  });

  it("resolves without the position when it takes more than a second", async () => {
    locate.mockReset().mockReturnValue(new Promise(() => undefined));
    transcribe.mockResolvedValue(reply("חניה ברחוב בוגרשוב"));
    resolve.mockResolvedValue(resolved);
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1), { timeout: 2500 });
    expect(resolve.mock.calls[0][2]).toBeUndefined();
  });

  it("does not explain a place that is exactly what was said", async () => {
    transcribe.mockResolvedValue(reply("חניה ברחוב בוגרשוב"));
    resolve.mockResolvedValue({ ...resolved, source: "snapped", spoken_as: "רחוב בוגרשוב" });
    const { onConfirm } = await record();
    await waitFor(() => expect(onConfirm).toHaveBeenCalledTimes(1));
    expect(onConfirm.mock.calls[0][0].note).toBeUndefined();
  });

  it("never searches for a booking or cancellation request", async () => {
    transcribe.mockResolvedValue(reply("אני נוסע לשרונה תזמין לי חניה"));
    const { onConfirm } = await record();
    await screen.findByText(voiceHe.unsupportedCommand);
    expect(onConfirm).not.toHaveBeenCalled();
    expect(interpret).not.toHaveBeenCalled();
  });

  it("drops a transcription that is still running when the driver changes the destination", async () => {
    let finish!: (v: unknown) => void;
    transcribe.mockReturnValue(new Promise((r) => { finish = r; }));
    const { onConfirm, view } = await record();
    view.rerender(<VoiceSearchPanel autoSearch onConfirmDestination={onConfirm} cancelSignal={1} />);
    finish(reply("חניה ליד שרונה"));
    await new Promise((r) => setTimeout(r, 20));
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("hands-free: turning it on says so and starts listening without another tap", async () => {
    render(<VoiceSearchPanel autoSearch onConfirmDestination={vi.fn()} />);
    await userEvent.setup().click(screen.getByLabelText(voiceHe.handsFree));
    expect(spoken).toHaveBeenCalledWith(voiceHe.handsFreeOn);
    expect(screen.getByText("mic")).toHaveAttribute("data-listens", "1");
  });

  it("hands-free: speaks the outcome of the search", async () => {
    transcribe.mockResolvedValue(reply("חניה ליד שרונה"));
    const user = userEvent.setup();
    render(<VoiceSearchPanel autoSearch onConfirmDestination={() => Promise.resolve("נוסע לשרונה, נמצאו 3 חניות")} />);
    await user.click(screen.getByLabelText(voiceHe.handsFree));
    await user.click(screen.getByText("mic"));
    await waitFor(() => expect(spoken).toHaveBeenLastCalledWith("נוסע לשרונה, נמצאו 3 חניות"));
  });
});
