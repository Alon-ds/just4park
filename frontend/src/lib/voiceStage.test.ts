import { describe, expect, it } from "vitest";
import { isProcessing, stageLabel, type VoiceStage } from "./voiceStage";
import { voiceHe } from "./voice";

describe("voiceStage", () => {
  it("isProcessing is true only for processing stages", () => {
    const yes: VoiceStage[] = ["transcribing", "understanding", "resolving"];
    for (const s of yes) expect(isProcessing(s)).toBe(true);
    expect(isProcessing("idle")).toBe(false);
    expect(isProcessing("failed")).toBe(false);
  });
  it("stageLabel maps stages to Hebrew labels", () => {
    expect(stageLabel("transcribing")).toBe(voiceHe.transcribing);
    expect(stageLabel("understanding")).toBe(voiceHe.understanding);
    expect(stageLabel("resolving")).toBe(voiceHe.resolving);
    expect(stageLabel("failed")).toBe(voiceHe.transcriptionFailed);
    expect(stageLabel("idle")).toBeNull();
  });
});
