import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { VoiceSearchButton } from "./VoiceSearchButton";
import { voiceHe } from "../lib/voice";

class FakeRecorder {
  static last: FakeRecorder | null = null;
  state: "inactive" | "recording" = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  onerror: (() => void) | null = null;
  static emit: Blob | null = new Blob(["abc"], { type: "audio/webm" });
  constructor(public stream: MediaStream) { FakeRecorder.last = this; }
  start() { this.state = "recording"; }
  stop() {
    this.state = "inactive";
    if (FakeRecorder.emit) this.ondataavailable?.({ data: FakeRecorder.emit });
    this.onstop?.();
  }
}

const trackStop = vi.fn();
const getUserMedia = vi.fn();

beforeEach(() => {
  trackStop.mockReset();
  getUserMedia.mockReset();
  getUserMedia.mockResolvedValue({ getTracks: () => [{ stop: trackStop }] });
  FakeRecorder.emit = new Blob(["abc"], { type: "audio/webm" });
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
});
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

describe("VoiceSearchButton", () => {
  it("does not request the microphone on render", () => {
    render(<VoiceSearchButton onRecordingComplete={vi.fn()} onError={vi.fn()} />);
    expect(getUserMedia).not.toHaveBeenCalled();
  });

  it("records, stops, releases tracks and returns the audio", async () => {
    const onDone = vi.fn();
    render(<VoiceSearchButton onRecordingComplete={onDone} onError={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: voiceHe.start }));
    expect(await screen.findByRole("button", { name: voiceHe.stop })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: voiceHe.stop }));
    expect(onDone).toHaveBeenCalledTimes(1);
    expect(onDone.mock.calls[0][0]).toBeInstanceOf(Blob);
    expect(trackStop).toHaveBeenCalled();
  });

  it("reports the start of a recording once per press, not on render", async () => {
    const onStart = vi.fn();
    render(<VoiceSearchButton onRecordingComplete={vi.fn()} onError={vi.fn()} onRecordingStart={onStart} />);
    expect(onStart).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: voiceHe.start }));
    await userEvent.click(await screen.findByRole("button", { name: voiceHe.stop }));
    expect(onStart).toHaveBeenCalledTimes(1);
  });

  it("cancel releases the microphone and never delivers audio", async () => {
    const onDone = vi.fn();
    render(<VoiceSearchButton onRecordingComplete={onDone} onError={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: voiceHe.start }));
    await userEvent.click(await screen.findByRole("button", { name: voiceHe.cancel }));
    expect(onDone).not.toHaveBeenCalled();
    expect(trackStop).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: voiceHe.start })).toBeInTheDocument();
  });

  it("reports permission denial", async () => {
    getUserMedia.mockRejectedValue(new DOMException("no", "NotAllowedError"));
    const onError = vi.fn();
    render(<VoiceSearchButton onRecordingComplete={vi.fn()} onError={onError} />);
    await userEvent.click(screen.getByRole("button", { name: voiceHe.start }));
    await waitFor(() => expect(onError).toHaveBeenCalledWith({ code: "PERMISSION_DENIED", message: voiceHe.permissionDenied }));
    expect(screen.getByRole("status")).toHaveTextContent(voiceHe.permissionDenied);
  });

  it("reports a missing microphone", async () => {
    getUserMedia.mockRejectedValue(new DOMException("none", "NotFoundError"));
    const onError = vi.fn();
    render(<VoiceSearchButton onRecordingComplete={vi.fn()} onError={onError} />);
    await userEvent.click(screen.getByRole("button", { name: voiceHe.start }));
    await waitFor(() => expect(onError.mock.calls[0][0].code).toBe("NO_MICROPHONE"));
  });

  it("reports an unsupported browser", async () => {
    vi.stubGlobal("MediaRecorder", undefined);
    const onError = vi.fn();
    render(<VoiceSearchButton onRecordingComplete={vi.fn()} onError={onError} />);
    await userEvent.click(screen.getByRole("button", { name: voiceHe.start }));
    expect(onError.mock.calls[0][0].code).toBe("UNSUPPORTED");
  });

  it("reports an empty recording", async () => {
    FakeRecorder.emit = null;
    const onDone = vi.fn();
    const onError = vi.fn();
    render(<VoiceSearchButton onRecordingComplete={onDone} onError={onError} />);
    await userEvent.click(screen.getByRole("button", { name: voiceHe.start }));
    await userEvent.click(await screen.findByRole("button", { name: voiceHe.stop }));
    expect(onDone).not.toHaveBeenCalled();
    expect(onError.mock.calls[0][0].code).toBe("EMPTY_RECORDING");
  });

  it("stops automatically after 20 seconds", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const onDone = vi.fn();
    render(<VoiceSearchButton onRecordingComplete={onDone} onError={vi.fn()} />);
    await act(async () => { screen.getByRole("button", { name: voiceHe.start }).click(); });
    await act(async () => { await vi.advanceTimersByTimeAsync(20_500); });
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("releases the microphone on unmount", async () => {
    const onDone = vi.fn();
    const { unmount } = render(<VoiceSearchButton onRecordingComplete={onDone} onError={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: voiceHe.start }));
    await screen.findByRole("button", { name: voiceHe.stop });
    unmount();
    expect(trackStop).toHaveBeenCalled();
    expect(onDone).not.toHaveBeenCalled();
  });

  it("shows busyLabel instead of the default uploading text", () => {
    render(<VoiceSearchButton onRecordingComplete={vi.fn()} onError={vi.fn()} busy busyLabel="מתמלל..." />);
    expect(screen.getByText("מתמלל...")).toBeInTheDocument();
    expect(screen.queryByText(voiceHe.uploading)).toBeNull();
  });
});
