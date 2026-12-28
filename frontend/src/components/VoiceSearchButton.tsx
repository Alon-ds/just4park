import { useCallback, useEffect, useRef, useState } from "react";
import { MAX_RECORDING_SECONDS, voiceHe, type VoiceError, type VoiceState } from "../lib/voice";

/** Props of the microphone button. */
export type VoiceSearchButtonProps = {
  /** Called with the recorded audio when recording ends. */
  onRecordingComplete: (audio: Blob) => void;
  /** Called when recording cannot start or fails. */
  onError: (error: VoiceError) => void;
  /** A recording was asked for. Called right away, before the microphone permission is answered. */
  onRecordingStart?: () => void;
  /** Parent is uploading/transcribing the audio. */
  busy?: boolean;
  /** Replaces the default busy text (e.g. the current processing stage). */
  busyLabel?: string;
  /** Disables the button. */
  disabled?: boolean;
  /** Increment to start listening without a click (hands-free). */
  autoStartSignal?: number;
  /** Stop by itself after the speaker goes quiet; give up if nothing is said. */
  autoStop?: boolean;
};

/** How long the speaker must be quiet (ms) before auto-stop ends the recording. */
const SILENCE_MS = 1400;
/** How long to wait (ms) for speech to begin before auto-stop gives up. */
const NO_SPEECH_MS = 6000;

/** Maps a microphone error to a VoiceError with a safe Hebrew message. */
function classifyError(err: unknown): VoiceError {
  const name = err instanceof DOMException || err instanceof Error ? err.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") {
    return { code: "PERMISSION_DENIED", message: voiceHe.permissionDenied };
  }
  if (name === "NotFoundError" || name === "OverconstrainedError") {
    return { code: "NO_MICROPHONE", message: voiceHe.noMicrophone };
  }
  return { code: "RECORDER_FAILED", message: voiceHe.recorderFailed };
}

/** True when the browser can record audio (microphone access and MediaRecorder). */
export function isVoiceSupported(): boolean {
  return typeof navigator !== "undefined"
    && !!navigator.mediaDevices?.getUserMedia
    && typeof MediaRecorder !== "undefined";
}

/** Microphone button: records up to the maximum length (optionally stopping when the speaker is quiet) and returns the audio. */
export function VoiceSearchButton({ onRecordingComplete, onError, onRecordingStart, busy = false, busyLabel, disabled = false, autoStartSignal = 0, autoStop = false }: VoiceSearchButtonProps) {
  const [state, setState] = useState<VoiceState>("idle");
  const [elapsed, setElapsed] = useState(0);
  const [message, setMessage] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const cancelledRef = useRef(false);
  const mountedRef = useRef(true);
  // Bumped on every start/cancel so a late getUserMedia result can be recognised as stale.
  const attemptRef = useRef(0);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const callbacksRef = useRef({ onRecordingComplete, onError, onRecordingStart });
  callbacksRef.current = { onRecordingComplete, onError, onRecordingStart };

  /** Stops the microphone and the silence detector. */
  const releaseStream = useCallback(() => {
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => undefined);
      audioCtxRef.current = null;
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  /** Cleans up and reports a recording error. */
  const fail = useCallback((error: VoiceError) => {
    releaseStream();
    recorderRef.current = null;
    chunksRef.current = [];
    if (mountedRef.current) {
      setState("error");
      setMessage(error.message);
      setElapsed(0);
    }
    callbacksRef.current.onError(error);
  }, [releaseStream]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cancelledRef.current = true;
      attemptRef.current += 1;
      const rec = recorderRef.current;
      if (rec && rec.state !== "inactive") {
        try { rec.stop(); } catch { /* already stopped */ }
      }
      releaseStream();
    };
  }, [releaseStream]);

  /** Ends the recording and keeps the audio. */
  const stop = useCallback(() => {
    const rec = recorderRef.current;
    if (!rec || rec.state === "inactive") return;
    setState("stopping");
    try { rec.stop(); } catch { fail({ code: "RECORDER_FAILED", message: voiceHe.recorderFailed }); }
  }, [fail]);

  /** Ends the recording and throws the audio away. */
  const cancel = useCallback(() => {
    cancelledRef.current = true;
    attemptRef.current += 1;
    const rec = recorderRef.current;
    if (rec && rec.state !== "inactive") {
      try { rec.stop(); } catch { /* already stopped */ }
    }
    releaseStream();
    recorderRef.current = null;
    chunksRef.current = [];
    setElapsed(0);
    setMessage(null);
    setState("idle");
  }, [releaseStream]);

  /** Asks for the microphone and starts recording. */
  const start = useCallback(async () => {
    if (!isVoiceSupported()) {
      fail({ code: "UNSUPPORTED", message: voiceHe.unsupported });
      return;
    }
    cancelledRef.current = false;
    const attempt = ++attemptRef.current;
    callbacksRef.current.onRecordingStart?.();
    setMessage(null);
    setElapsed(0);
    setState("requesting_permission");

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      if (attempt === attemptRef.current) fail(classifyError(err));
      return;
    }
    if (attempt !== attemptRef.current || !mountedRef.current) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }

    streamRef.current = stream;
    let recorder: MediaRecorder;
    try {
      recorder = new MediaRecorder(stream);
    } catch (err) {
      fail(classifyError(err));
      return;
    }
    recorderRef.current = recorder;
    chunksRef.current = [];

    recorder.ondataavailable = (e: BlobEvent) => {
      if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
    };
    recorder.onerror = () => fail({ code: "RECORDER_FAILED", message: voiceHe.recorderFailed });
    recorder.onstop = () => {
      const wasCancelled = cancelledRef.current;
      const chunks = chunksRef.current;
      const type = recorder.mimeType || chunks[0]?.type || "audio/webm";
      releaseStream();
      recorderRef.current = null;
      chunksRef.current = [];
      if (wasCancelled || !mountedRef.current) return;
      const blob = new Blob(chunks, { type });
      if (blob.size === 0) {
        fail({ code: "EMPTY_RECORDING", message: voiceHe.emptyRecording });
        return;
      }
      setState("success");
      setElapsed(0);
      callbacksRef.current.onRecordingComplete(blob);
    };

    recorder.start();
    setState("recording");
    const startedAt = Date.now();
    timerRef.current = window.setInterval(() => {
      const seconds = Math.floor((Date.now() - startedAt) / 1000);
      setElapsed(Math.min(seconds, MAX_RECORDING_SECONDS));
      if (seconds >= MAX_RECORDING_SECONDS) stop();
    }, 250);
    if (autoStop && typeof AudioContext !== "undefined") {
      const ctx = new AudioContext();
      audioCtxRef.current = ctx;
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      ctx.createMediaStreamSource(stream).connect(analyser);
      const buf = new Uint8Array(analyser.fftSize);
      let heard = false;
      let lastLoud = Date.now();
      const vad = window.setInterval(() => {
        if (attempt !== attemptRef.current || audioCtxRef.current !== ctx) { window.clearInterval(vad); return; }
        analyser.getByteTimeDomainData(buf);
        let peak = 0;
        for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
        const now = Date.now();
        if (peak > 12) { heard = true; lastLoud = now; }
        if (heard && now - lastLoud > SILENCE_MS) { window.clearInterval(vad); stop(); }
        else if (!heard && now - startedAt > NO_SPEECH_MS) { window.clearInterval(vad); cancel(); }
      }, 100);
    }
  }, [autoStop, cancel, fail, releaseStream, stop]);

  useEffect(() => {
    if (autoStartSignal > 0) void start();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoStartSignal]);

  const effective: VoiceState = busy && (state === "idle" || state === "success") ? "uploading" : state;
  const recording = effective === "recording";
  const working = effective === "requesting_permission" || effective === "stopping" || effective === "uploading";

  const statusText =
    effective === "requesting_permission" ? voiceHe.requesting
    : effective === "recording" ? voiceHe.recording
    : effective === "stopping" ? voiceHe.stopping
    : effective === "uploading" ? (busyLabel ?? voiceHe.uploading)
    : effective === "error" ? message
    : effective === "success" ? voiceHe.success
    : null;

  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");

  return (
    <div className="voice-search" data-state={effective}>
      <button
        type="button"
        className={`tool-btn voice-btn${recording ? " recording" : ""}`}
        aria-label={recording ? voiceHe.stop : voiceHe.start}
        aria-pressed={recording}
        disabled={disabled || working}
        onClick={() => { if (recording) stop(); else void start(); }}
      >
        <span aria-hidden="true">{recording ? "⏹" : "🎤"}</span>
      </button>
      {recording && (
        <>
          <span className="voice-indicator" aria-hidden="true" style={{ color: "#d33" }}>●</span>
          <span className="voice-timer" aria-hidden="true">{mm}:{ss}</span>
          <button type="button" className="tool-btn" aria-label={voiceHe.cancel} onClick={cancel}>
            ✕
          </button>
        </>
      )}
      {statusText && <span role="status" aria-live="polite" className="muted small">{statusText}</span>}
    </div>
  );
}
