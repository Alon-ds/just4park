import { useCallback, useEffect, useRef, useState } from "react";

export const MAX_RECORDING_MS = 20_000;

export type VoiceRecorderStatus = "idle" | "requesting" | "recording" | "recorded" | "error";
export type VoiceRecorderError = "unsupported" | "denied" | "noDevice" | "failed";

export interface VoiceRecording {
  blob: Blob;
  mimeType: string;
  durationMs: number;
  limitReached: boolean;
}

// Chrome and Android record WebM/Opus; Safari and iOS record MP4/AAC.
const MIME_CANDIDATES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];

function pickMimeType(): string | undefined {
  return MIME_CANDIDATES.find((type) => MediaRecorder.isTypeSupported(type));
}

export function isVoiceRecordingSupported(): boolean {
  return (
    typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices?.getUserMedia === "function" &&
    typeof MediaRecorder !== "undefined"
  );
}

function classifyError(err: unknown): VoiceRecorderError {
  const name = err instanceof DOMException ? err.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "denied";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "noDevice";
  return "failed";
}

export function useVoiceRecorder(onRecorded: (recording: VoiceRecording) => void) {
  const [status, setStatus] = useState<VoiceRecorderStatus>("idle");
  const [error, setError] = useState<VoiceRecorderError | null>(null);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [limitReached, setLimitReached] = useState(false);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const startedAtRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const requestIdRef = useRef(0);
  const onRecordedRef = useRef(onRecorded);
  onRecordedRef.current = onRecorded;

  const release = useCallback(() => {
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    recorderRef.current = null;
  }, []);

  const start = useCallback(async () => {
    if (recorderRef.current || streamRef.current) return;
    if (!isVoiceRecordingSupported()) {
      setError("unsupported");
      setStatus("error");
      return;
    }
    const requestId = ++requestIdRef.current;
    setError(null);
    setLimitReached(false);
    setElapsedMs(0);
    setStatus("requesting");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      if (requestIdRef.current !== requestId) return;
      setError(classifyError(err));
      setStatus("error");
      return;
    }
    // Cancelled or unmounted while the permission prompt was open.
    if (requestIdRef.current !== requestId) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    try {
      const mimeType = pickMimeType();
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      streamRef.current = stream;
      recorderRef.current = recorder;
      chunksRef.current = [];
      let hitLimit = false;

      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onerror = () => {
        if (requestIdRef.current !== requestId) return;
        requestIdRef.current += 1;
        release();
        setError("failed");
        setStatus("error");
      };
      recorder.onstop = () => {
        // A cancel or unmount already released everything and bumped the request id.
        if (requestIdRef.current !== requestId) return;
        const durationMs = Math.min(Date.now() - startedAtRef.current, MAX_RECORDING_MS);
        const type = recorder.mimeType || mimeType || "audio/webm";
        const chunks = chunksRef.current;
        chunksRef.current = [];
        release();
        if (chunks.length === 0) {
          setError("failed");
          setStatus("error");
          return;
        }
        setLimitReached(hitLimit);
        setElapsedMs(durationMs);
        setStatus("recorded");
        onRecordedRef.current({ blob: new Blob(chunks, { type }), mimeType: type, durationMs, limitReached: hitLimit });
      };

      startedAtRef.current = Date.now();
      recorder.start();
      setStatus("recording");
      timerRef.current = setInterval(() => {
        const elapsed = Date.now() - startedAtRef.current;
        setElapsedMs(Math.min(elapsed, MAX_RECORDING_MS));
        if (elapsed >= MAX_RECORDING_MS && recorder.state === "recording") {
          hitLimit = true;
          recorder.stop();
        }
      }, 200);
    } catch {
      release();
      setError("failed");
      setStatus("error");
    }
  }, [release]);

  const stop = useCallback(() => {
    const recorder = recorderRef.current;
    if (recorder && recorder.state === "recording") recorder.stop();
  }, []);

  const cancel = useCallback(() => {
    requestIdRef.current += 1;
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
    release();
    chunksRef.current = [];
    setError(null);
    setLimitReached(false);
    setElapsedMs(0);
    setStatus("idle");
  }, [release]);

  useEffect(
    () => () => {
      requestIdRef.current += 1;
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") recorder.stop();
      release();
    },
    [release],
  );

  return { status, error, elapsedMs, limitReached, start, stop, cancel };
}
