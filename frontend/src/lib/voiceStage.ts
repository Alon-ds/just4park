import { voiceHe } from "./voice";

export type VoiceStage =
  | "idle"
  | "transcribing"
  | "understanding"
  | "resolving"
  | "failed";

export function isProcessing(stage: VoiceStage): boolean {
  return (
    stage === "transcribing" ||
    stage === "understanding" ||
    stage === "resolving"
  );
}

export function stageLabel(stage: VoiceStage): string | null {
  switch (stage) {
    case "transcribing":
      return voiceHe.transcribing;
    case "understanding":
      return voiceHe.understanding;
    case "resolving":
      return voiceHe.resolving;
    case "failed":
      return voiceHe.transcriptionFailed;
    default:
      return null;
  }
}
