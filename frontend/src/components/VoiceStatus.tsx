import { voiceHe } from "../lib/voice";
import { isProcessing, stageLabel, type VoiceStage } from "../lib/voiceStage";

/** Props: the current stage and the actions the user can take. */
export type VoiceStatusProps = {
  stage: VoiceStage;
  /** Cancels the request while it is processing. */
  onCancel: () => void;
  /** Tries the recording again after a failure. */
  onRetry: () => void;
  /** Gives up on voice and lets the user type the destination. */
  onTypeInstead: () => void;
  /** Disables the retry button. */
  disabled?: boolean;
};

/** Status area under the microphone: a cancel button while processing, and retry or type-instead after a failure. */
export function VoiceStatus({ stage, onCancel, onRetry, onTypeInstead, disabled }: VoiceStatusProps) {
  const label = stageLabel(stage);
  if (!label) return null;

  if (stage === "failed") {
    return (
      <div className="voice-status voice-status-failed">
        <span role="alert" className="small">{label}</span>
        <button type="button" className="tool-btn" disabled={disabled} onClick={onRetry}>{voiceHe.retry}</button>
        <button type="button" className="tool-btn" onClick={onTypeInstead}>{voiceHe.typeInstead}</button>
      </div>
    );
  }

  // The microphone button shows and announces the stage label; only the cancel action is added here.
  if (!isProcessing(stage)) return null;
  return (
    <div className="voice-status">
      <button type="button" className="tool-btn" onClick={onCancel}>{voiceHe.cancelProcessing}</button>
    </div>
  );
}
