import { he } from "../i18n/he";
import { useVoiceRecorder, type VoiceRecording } from "../lib/useVoiceRecorder";

export interface VoiceSearchButtonProps {
  onRecorded: (recording: VoiceRecording) => void;
  disabled?: boolean;
}

function formatElapsed(ms: number): string {
  const total = Math.floor(ms / 1000);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

// Records a short voice request. Transcription is a later phase: the recording is handed to the parent.
export function VoiceSearchButton({ onRecorded, disabled }: VoiceSearchButtonProps) {
  const { status, error, elapsedMs, limitReached, start, stop, cancel } = useVoiceRecorder(onRecorded);

  return (
    <div className="voice-search">
      {(status === "idle" || status === "recorded" || status === "error") && (
        <button
          type="button"
          className="tool-btn"
          aria-label={he.voice.startAria}
          disabled={disabled}
          onClick={() => void start()}
        >
          {he.voice.start}
        </button>
      )}
      {status === "requesting" && (
        <>
          <span role="status" className="muted small">{he.voice.requesting}</span>
          <button type="button" className="tool-btn" onClick={cancel}>{he.voice.cancel}</button>
        </>
      )}
      {status === "recording" && (
        <>
          <span role="status" className="muted small">
            {he.voice.recording} {formatElapsed(elapsedMs)}
          </span>
          <button type="button" className="tool-btn" onClick={stop}>{he.voice.stop}</button>
          <button type="button" className="tool-btn" onClick={cancel}>{he.voice.cancel}</button>
        </>
      )}
      {status === "recorded" && (
        <span role="status" className="muted small">
          {limitReached ? he.voice.limitReached : he.voice.recorded} ({formatElapsed(elapsedMs)})
        </span>
      )}
      {status === "error" && error && (
        <p role="alert" className="muted small" style={{ margin: "0.25rem 0" }}>{he.voice[error]}</p>
      )}
    </div>
  );
}
