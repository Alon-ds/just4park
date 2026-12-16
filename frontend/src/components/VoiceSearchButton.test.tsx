import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import { PLACES } from "../lib/places";
import { VoiceSearchButton } from "./VoiceSearchButton";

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
const SAY_BOOKINGS = "\u05ea\u05e8\u05d0\u05d4 \u05dc\u05d9 \u05d0\u05ea \u05d4\u05d4\u05d6\u05de\u05e0\u05d5\u05ea \u05e9\u05dc\u05d9";
const place = (id: string) => PLACES.find((p) => p.id === id)!;

async function speak(user: ReturnType<typeof userEvent.setup>, text: string, onDestination = vi.fn()) {
  render(<VoiceSearchButton transcribe={() => Promise.resolve(text)} onDestination={onDestination} />);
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

  it("explains unknown destinations and unsupported commands without setting anything", async () => {
    const user = userEvent.setup();
    const onDestination = await speak(user, SAY_UNKNOWN);
    expect(screen.getByText(he.voice.destinationNotFound)).toBeInTheDocument();

    const field = screen.getByLabelText(he.voice.transcriptLabel);
    await user.clear(field);
    await user.type(field, SAY_BOOKINGS);
    expect(screen.getByText(he.voice.commandUnsupported)).toBeInTheDocument();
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
