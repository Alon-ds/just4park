import { voiceHe } from "./voice";

/** Stage of handling a recorded request: transcribe, understand, resolve the place, or failed. */
export type VoiceStage =
  | "idle"
  | "transcribing"
  | "understanding"
  | "resolving"
  | "failed";

/** True while the request is being worked on (any stage between recording and result). */
export function isProcessing(stage: VoiceStage): boolean {
  return (
    stage === "transcribing" ||
    stage === "understanding" ||
    stage === "resolving"
  );
}

/** Hebrew status text for a stage, or null when there is nothing to show. */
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
