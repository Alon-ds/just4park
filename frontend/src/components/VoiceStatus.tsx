import { voiceHe } from "../lib/voice";
import { isProcessing, stageLabel, type VoiceStage } from "../lib/voiceStage";

export type VoiceStatusProps = {
  stage: VoiceStage;
  onCancel: () => void;
  onRetry: () => void;
  onTypeInstead: () => void;
  disabled?: boolean;
};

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
