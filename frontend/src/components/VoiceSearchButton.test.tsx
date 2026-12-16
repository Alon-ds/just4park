import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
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
});
