import { useEffect, useRef, useState } from "react";
import { errorMessage } from "../api/client";
import { he } from "../i18n/he";
import { useVoiceRecorder, type VoiceRecording } from "../lib/useVoiceRecorder";

export interface VoiceSearchButtonProps {
  onRecorded?: (recording: VoiceRecording) => void;
  /** Converts a recording to text. Without it the component only records. */
  transcribe?: (recording: VoiceRecording) => Promise<string>;
  onTranscript?: (text: string) => void;
  disabled?: boolean;
}

function formatElapsed(ms: number): string {
  const total = Math.floor(ms / 1000);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

// Records a short voice request and shows an editable transcript. The transcript never starts a search by itself.
export function VoiceSearchButton({ onRecorded, transcribe, onTranscript, disabled }: VoiceSearchButtonProps) {
  const [transcribing, setTranscribing] = useState(false);
  const [transcript, setTranscript] = useState<string | null>(null);
  const [transcribeError, setTranscribeError] = useState<string | null>(null);
  const attemptRef = useRef(0);
  const transcribeRef = useRef(transcribe);
  transcribeRef.current = transcribe;
  const onTranscriptRef = useRef(onTranscript);
  onTranscriptRef.current = onTranscript;

  useEffect(() => () => { attemptRef.current += 1; }, []);

  function handleRecorded(recording: VoiceRecording) {
    onRecorded?.(recording);
    const run = transcribeRef.current;
    if (!run) return;
    const attempt = ++attemptRef.current;
    setTranscribing(true);
    setTranscribeError(null);
    setTranscript(null);
    run(recording)
      .then((text) => {
        if (attemptRef.current !== attempt) return;
        setTranscript(text);
        onTranscriptRef.current?.(text);
      })
      .catch((err: unknown) => {
        if (attemptRef.current !== attempt) return;
        setTranscribeError(errorMessage(err));
      })
      .finally(() => {
        if (attemptRef.current === attempt) setTranscribing(false);
      });
  }

  const { status, error, elapsedMs, limitReached, start, stop, cancel } = useVoiceRecorder(handleRecorded);

  function discardTranscription() {
    attemptRef.current += 1;
    setTranscribing(false);
    setTranscript(null);
    setTranscribeError(null);
  }

  function startRecording() {
    discardTranscription();
    void start();
  }

  function cancelAll() {
    discardTranscription();
    cancel();
  }

  const showStart = (status === "idle" || status === "recorded" || status === "error") && !transcribing;

  return (
    <div className="voice-search">
      {showStart && (
        <button
          type="button"
          className="tool-btn"
          aria-label={he.voice.startAria}
          disabled={disabled}
          onClick={startRecording}
        >
          {he.voice.start}
        </button>
      )}
      {status === "requesting" && (
        <>
          <span role="status" className="muted small">{he.voice.requesting}</span>
          <button type="button" className="tool-btn" onClick={cancelAll}>{he.voice.cancel}</button>
        </>
      )}
      {status === "recording" && (
        <>
          <span role="status" className="muted small">
            {he.voice.recording} {formatElapsed(elapsedMs)}
          </span>
          <button type="button" className="tool-btn" onClick={stop}>{he.voice.stop}</button>
          <button type="button" className="tool-btn" onClick={cancelAll}>{he.voice.cancel}</button>
        </>
      )}
      {status === "recorded" && !transcribing && transcript === null && !transcribeError && (
        <span role="status" className="muted small">
          {limitReached ? he.voice.limitReached : he.voice.recorded} ({formatElapsed(elapsedMs)})
        </span>
      )}
      {transcribing && (
        <>
          <span role="status" className="muted small">{he.voice.transcribing}</span>
          <button type="button" className="tool-btn" onClick={discardTranscription}>{he.voice.cancel}</button>
        </>
      )}
      {transcript !== null && (
        <label className="muted small">
          {he.voice.transcriptLabel}
          <input
            type="text"
            dir="rtl"
            value={transcript}
            onChange={(e) => {
              setTranscript(e.target.value);
              onTranscriptRef.current?.(e.target.value);
            }}
          />
        </label>
      )}
      {status === "error" && error && (
        <p role="alert" className="muted small" style={{ margin: "0.25rem 0" }}>{he.voice[error]}</p>
      )}
      {transcribeError && (
        <p role="alert" className="muted small" style={{ margin: "0.25rem 0" }}>{transcribeError}</p>
      )}
    </div>
  );
}
