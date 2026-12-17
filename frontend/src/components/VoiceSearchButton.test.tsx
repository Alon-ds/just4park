import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import { PLACES } from "../lib/places";
import type { VoiceCommand } from "../lib/voiceCommand";
import { VoiceSearchButton, type VoiceFollowUpResult } from "./VoiceSearchButton";

class FakeMediaRecorder {
  static instances: FakeMediaRecorder[] = [];
  static isTypeSupported = (type: string) => type === "audio/webm;codecs=opus";
  state: "inactive" | "recording" = "inactive";
  mimeType: string;
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public stream: MediaStream, options?: { mimeType?: string }) {
    this.mimeType = options?.mimeType ?? "";
    FakeMediaRecorder.instances.push(this);
  }
  start() { this.state = "recording"; }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["audio"], { type: this.mimeType }) });
    this.onstop?.();
  }
}

const SAY_SARONA = "\u05ea\u05de\u05e6\u05d0 \u05dc\u05d9 \u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05e9\u05e8\u05d5\u05e0\u05d4";
const SAY_MARKET = "\u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05e9\u05d5\u05e7";
const SAY_UNKNOWN = "\u05d7\u05e0\u05d9\u05d4 \u05dc\u05d9\u05d3 \u05d4\u05db\u05d5\u05ea\u05dc";
const SAY_PAY = "\u05ea\u05e9\u05dc\u05dd \u05e2\u05dc \u05d4\u05d7\u05e0\u05d9\u05d4";
const place = (id: string) => PLACES.find((p) => p.id === id)!;

async function speak(
  user: ReturnType<typeof userEvent.setup>,
  text: string,
  onDestination = vi.fn(),
  onFollowUp?: (command: VoiceCommand) => VoiceFollowUpResult,
) {
  render(
    <VoiceSearchButton transcribe={() => Promise.resolve(text)} onDestination={onDestination} onFollowUp={onFollowUp} />,
  );
  await user.click(screen.getByRole("button", { name: he.voice.startAria }));
  await user.click(await screen.findByRole("button", { name: he.voice.stop }));
  await screen.findByLabelText(he.voice.transcriptLabel);
  return onDestination;
}

const trackStop = vi.fn();
const getUserMedia = vi.fn();

function setMicrophone(impl: () => Promise<MediaStream>) {
  getUserMedia.mockImplementation(impl);
}

const okStream = () => Promise.resolve({ getTracks: () => [{ stop: trackStop }] } as unknown as MediaStream);

beforeEach(() => {
  FakeMediaRecorder.instances = [];
  trackStop.mockClear();
  getUserMedia.mockReset();
  setMicrophone(okStream);
  vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("VoiceSearchButton", () => {
  it("records, stops and hands the audio to the parent", async () => {
    const user = userEvent.setup();
    const onRecorded = vi.fn();
    render(<VoiceSearchButton onRecorded={onRecorded} />);

    await user.click(screen.getByRole("button", { name: he.voice.startAria }));
    expect(await screen.findByText(new RegExp(he.voice.recording))).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: he.voice.stop }));
    expect(onRecorded).toHaveBeenCalledTimes(1);
    const recording = onRecorded.mock.calls[0][0];
    expect(recording.mimeType).toBe("audio/webm;codecs=opus");
    expect(recording.blob.size).toBeGreaterThan(0);
    expect(recording.limitReached).toBe(false);
    expect(trackStop).toHaveBeenCalled();
    expect(screen.getByText(new RegExp(he.voice.recorded))).toBeInTheDocument();
  });

  it("discards the audio and releases the microphone on cancel", async () => {
    const user = userEvent.setup();
    const onRecorded = vi.fn();
    render(<VoiceSearchButton onRecorded={onRecorded} />);

    await user.click(screen.getByRole("button", { name: he.voice.startAria }));
    await user.click(await screen.findByRole("button", { name: he.voice.cancel }));

    expect(onRecorded).not.toHaveBeenCalled();
    expect(trackStop).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: he.voice.startAria })).toBeInTheDocument();
  });

  it("stops by itself after 20 seconds and reports the limit", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const onRecorded = vi.fn();
    render(<VoiceSearchButton onRecorded={onRecorded} />);

    await user.click(screen.getByRole("button", { name: he.voice.startAria }));
    await screen.findByText(new RegExp(he.voice.recording));
    await act(async () => { vi.advanceTimersByTime(20_500); });

    expect(onRecorded).toHaveBeenCalledTimes(1);
    expect(onRecorded.mock.calls[0][0].limitReached).toBe(true);
    expect(onRecorded.mock.calls[0][0].durationMs).toBeLessThanOrEqual(20_000);
    expect(screen.getByText(new RegExp(he.voice.limitReached))).toBeInTheDocument();
  });

  it.each([
    ["NotAllowedError", he.voice.denied],
    ["NotFoundError", he.voice.noDevice],
    ["AbortError", he.voice.failed],
  ])("shows a manual-entry message when the microphone fails with %s", async (name, message) => {
    setMicrophone(() => Promise.reject(new DOMException("x", name)));
    const user = userEvent.setup();
    render(<VoiceSearchButton onRecorded={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: he.voice.startAria }));

    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.getByRole("button", { name: he.voice.startAria })).toBeEnabled();
  });

  it("explains when the browser cannot record", async () => {
    vi.stubGlobal("MediaRecorder", undefined);
    const user = userEvent.setup();
    render(<VoiceSearchButton onRecorded={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: he.voice.startAria }));

    expect(await screen.findByRole("alert")).toHaveTextContent(he.voice.unsupported);
    expect(getUserMedia).not.toHaveBeenCalled();
  });

  it("releases a microphone granted after the user already cancelled", async () => {
    let grant: (stream: MediaStream) => void = () => undefined;
    setMicrophone(() => new Promise<MediaStream>((resolve) => { grant = resolve; }));
    const user = userEvent.setup();
    const onRecorded = vi.fn();
    render(<VoiceSearchButton onRecorded={onRecorded} />);

    await user.click(screen.getByRole("button", { name: he.voice.startAria }));
    await user.click(screen.getByRole("button", { name: he.voice.cancel }));
    await act(async () => { grant({ getTracks: () => [{ stop: trackStop }] } as unknown as MediaStream); });

    expect(trackStop).toHaveBeenCalled();
    expect(FakeMediaRecorder.instances).toHaveLength(0);
    expect(onRecorded).not.toHaveBeenCalled();
  });

  it("stops recording when the component unmounts", async () => {
    const user = userEvent.setup();
    const onRecorded = vi.fn();
    const { unmount } = render(<VoiceSearchButton onRecorded={onRecorded} />);
    await user.click(screen.getByRole("button", { name: he.voice.startAria }));
    await screen.findByText(new RegExp(he.voice.recording));

    unmount();

    expect(trackStop).toHaveBeenCalled();
    expect(onRecorded).not.toHaveBeenCalled();
  });

  it("transcribes the recording and lets the user edit the text", async () => {
    const user = userEvent.setup();
    const transcribe = vi.fn().mockResolvedValue("hello sarona");
    const onTranscript = vi.fn();
    render(<VoiceSearchButton transcribe={transcribe} onTranscript={onTranscript} />);

    await user.click(screen.getByRole("button", { name: he.voice.startAria }));
    await user.click(await screen.findByRole("button", { name: he.voice.stop }));

    const field = await screen.findByLabelText(he.voice.transcriptLabel);
    expect(field).toHaveValue("hello sarona");
    expect(transcribe).toHaveBeenCalledTimes(1);
    expect(onTranscript).toHaveBeenLastCalledWith("hello sarona");

    await user.clear(field);
    await user.type(field, "edited");
    expect(onTranscript).toHaveBeenLastCalledWith("edited");
  });

  it("keeps manual entry available when transcription fails", async () => {
    const user = userEvent.setup();
    const transcribe = vi.fn().mockRejectedValue(new Error("down"));
    render(<VoiceSearchButton transcribe={transcribe} />);

    await user.click(screen.getByRole("button", { name: he.voice.startAria }));
    await user.click(await screen.findByRole("button", { name: he.voice.stop }));

    expect(await screen.findByRole("alert")).toHaveTextContent(he.common.genericError);
    expect(screen.queryByLabelText(he.voice.transcriptLabel)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: he.voice.startAria })).toBeEnabled();
  });

  it("ignores a transcript that arrives after the user cancelled", async () => {
    const user = userEvent.setup();
    let finish: (text: string) => void = () => undefined;
    const transcribe = vi.fn(() => new Promise<string>((resolve) => { finish = resolve; }));
    render(<VoiceSearchButton transcribe={transcribe} />);

    await user.click(screen.getByRole("button", { name: he.voice.startAria }));
    await user.click(await screen.findByRole("button", { name: he.voice.stop }));
    await user.click(await screen.findByRole("button", { name: he.voice.cancel }));
    await act(async () => { finish("late"); });

    expect(screen.queryByLabelText(he.voice.transcriptLabel)).not.toBeInTheDocument();
  });

  it("sets the destination only after the user confirms the recognised place", async () => {
    const user = userEvent.setup();
    const onDestination = await speak(user, SAY_SARONA);
    const sarona = place("sarona");

    expect(onDestination).not.toHaveBeenCalled();
    expect(screen.getByText(sarona.name)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: he.voice.confirmDestination }));

    expect(onDestination).toHaveBeenCalledWith({ name: sarona.name, lat: sarona.lat, lon: sarona.lon });
    expect(screen.getByText(he.voice.destinationSet)).toBeInTheDocument();
  });

  it("asks the user to pick when the destination is ambiguous", async () => {
    const user = userEvent.setup();
    const onDestination = await speak(user, SAY_MARKET);
    const levinsky = place("levinsky-market");

    expect(screen.getByRole("group", { name: he.voice.chooseDestination })).toBeInTheDocument();
    expect(onDestination).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: levinsky.name }));

    expect(onDestination).toHaveBeenCalledWith({ name: levinsky.name, lat: levinsky.lat, lon: levinsky.lon });
  });

  it("explains unknown destinations and refused payment commands without setting anything", async () => {
    const user = userEvent.setup();
    const onDestination = await speak(user, SAY_UNKNOWN);
    expect(screen.getByText(he.voice.destinationNotFound)).toBeInTheDocument();

    const field = screen.getByLabelText(he.voice.transcriptLabel);
    await user.clear(field);
    await user.type(field, SAY_PAY);
    expect(screen.getByText(he.voice.transactionNeedsScreen)).toBeInTheDocument();
    expect(onDestination).not.toHaveBeenCalled();
  });

  it("re-reads an edited transcript and asks for confirmation again", async () => {
    const user = userEvent.setup();
    const onDestination = await speak(user, SAY_SARONA);
    await user.click(screen.getByRole("button", { name: he.voice.confirmDestination }));

    const field = screen.getByLabelText(he.voice.transcriptLabel);
    await user.clear(field);
    await user.type(field, SAY_MARKET);

    expect(screen.queryByText(he.voice.destinationSet)).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: he.voice.chooseDestination })).toBeInTheDocument();
    expect(onDestination).toHaveBeenCalledTimes(1);
  });
});

describe("VoiceSearchButton follow-up commands", () => {
  const speakSpy = vi.fn();
  const cancelSpy = vi.fn();

  beforeEach(() => {
    speakSpy.mockReset();
    cancelSpy.mockReset();
    localStorage.clear();
    vi.stubGlobal("speechSynthesis", { speak: speakSpy, cancel: cancelSpy });
    vi.stubGlobal("SpeechSynthesisUtterance", class { constructor(public text: string) {} lang = "" });
    Object.defineProperty(window, "speechSynthesis", { value: { speak: speakSpy, cancel: cancelSpy }, configurable: true });
  });

  it("runs a follow-up as soon as it is transcribed and speaks the reply in Hebrew", async () => {
    const user = userEvent.setup();
    const onFollowUp = vi.fn().mockReturnValue({ message: "reply text" });
    await speak(user, "find cheaper parking", vi.fn(), onFollowUp);

    expect(onFollowUp).toHaveBeenCalledTimes(1);
    expect(onFollowUp.mock.calls[0][0]).toMatchObject({ intent: "sort_price", status: "command" });
    expect(screen.getByText("reply text")).toBeInTheDocument();
    expect(speakSpy).toHaveBeenCalledTimes(1);
    expect(speakSpy.mock.calls[0][0]).toMatchObject({ text: "reply text", lang: "he-IL" });
  });

  it("waits for a tap before running an edited follow-up", async () => {
    const user = userEvent.setup();
    const onFollowUp = vi.fn().mockReturnValue({ message: "after edit" });
    await speak(user, SAY_UNKNOWN, vi.fn(), onFollowUp);
    expect(onFollowUp).not.toHaveBeenCalled();

    const field = screen.getByLabelText(he.voice.transcriptLabel);
    await user.clear(field);
    await user.type(field, "navigate there");
    expect(onFollowUp).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: he.voice.runCommand }));

    expect(onFollowUp).toHaveBeenCalledTimes(1);
    expect(screen.getByText("after edit")).toBeInTheDocument();
  });

  it("mutes spoken replies, remembers the choice, and still shows the text", async () => {
    const user = userEvent.setup();
    const onFollowUp = vi.fn().mockReturnValue({ message: "silent reply" });
    await speak(user, "find cheaper parking", vi.fn(), onFollowUp);
    expect(speakSpy).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: he.voice.mute }));
    expect(localStorage.getItem("j4p_voice_muted")).toBe("1");
    expect(cancelSpy).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: he.voice.unmute })).toHaveAttribute("aria-pressed", "true");

    const field = screen.getByLabelText(he.voice.transcriptLabel);
    await user.clear(field);
    await user.type(field, "navigate there");
    await user.click(screen.getByRole("button", { name: he.voice.runCommand }));

    expect(screen.getByText("silent reply")).toBeInTheDocument();
    expect(speakSpy).toHaveBeenCalledTimes(1);
  });

  it("starts muted when the user muted earlier", async () => {
    localStorage.setItem("j4p_voice_muted", "1");
    const user = userEvent.setup();
    await speak(user, "find cheaper parking", vi.fn(), vi.fn().mockReturnValue({ message: "quiet" }));
    expect(screen.getByText("quiet")).toBeInTheDocument();
    expect(speakSpy).not.toHaveBeenCalled();
  });

  it("offers navigation as a link the user taps, never opened on its own", async () => {
    const user = userEvent.setup();
    await speak(user, "navigate there", vi.fn(), () => ({
      message: "ready",
      action: { label: "open maps", href: "https://maps.example/x" },
    }));
    const link = screen.getByRole("link", { name: "open maps" });
    expect(link).toHaveAttribute("href", "https://maps.example/x");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));

  });

  it("refuses payments and bookings by voice without running any follow-up", async () => {
    const user = userEvent.setup();
    const onFollowUp = vi.fn();
    await speak(user, SAY_PAY, vi.fn(), onFollowUp);

    expect(onFollowUp).not.toHaveBeenCalled();
    expect(screen.getByText(he.voice.transactionNeedsScreen)).toBeInTheDocument();
    expect(speakSpy.mock.calls[0][0]).toMatchObject({ text: he.voice.transactionNeedsScreen });
  });
});
