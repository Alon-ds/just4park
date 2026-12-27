import { voiceHe } from "../lib/voice";
import { isProcessing, stageLabel, type VoiceStage } from "../lib/voiceStage";

export type VoiceStatusProps = {
  stage: VoiceStage;
  onCancel: () => void;
  onRetry: () => void;
  onTypeInstead: () => void;
};

export function VoiceStatus({ stage, onCancel, onRetry, onTypeInstead }: VoiceStatusProps) {
  const label = stageLabel(stage);
  if (!label) return null;

  if (stage === "failed") {
    return (
      <div className="voice-status voice-status-failed">
        <span role="alert" className="small">{label}</span>
        <button type="button" className="tool-btn" onClick={onRetry}>{voiceHe.retry}</button>
        <button type="button" className="tool-btn" onClick={onTypeInstead}>{voiceHe.typeInstead}</button>
      </div>
    );
  }

  return (
    <div className="voice-status">
      <span role="status" aria-live="polite" className="muted small">{label}</span>
      {isProcessing(stage) && (
        <button type="button" className="tool-btn" onClick={onCancel}>{voiceHe.cancelProcessing}</button>
      )}
    </div>
  );
}
