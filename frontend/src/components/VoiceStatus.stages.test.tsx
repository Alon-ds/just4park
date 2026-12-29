import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { voiceHe } from "../lib/voice";
import { VoiceSearchButton } from "./VoiceSearchButton";
import { VoiceStatus } from "./VoiceStatus";

const noop = () => undefined;

describe("processing stage text", () => {
  it("appears exactly once with the real button and the status", () => {
    render(
      <>
        <VoiceSearchButton onRecordingComplete={noop} onError={noop} busy busyLabel={voiceHe.transcribing} />
        <VoiceStatus stage="transcribing" onCancel={noop} onRetry={noop} onTypeInstead={noop} />
      </>,
    );
    expect(screen.getAllByText(voiceHe.transcribing)).toHaveLength(1);
    expect(screen.getAllByRole("status")).toHaveLength(1);
  });
});
