import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { VoiceStatus } from "./VoiceStatus";
import { voiceHe } from "../lib/voice";

const noop = () => undefined;

describe("VoiceStatus", () => {
  it("renders nothing when idle", () => {
    const { container } = render(<VoiceStatus stage="idle" onCancel={noop} onRetry={noop} onTypeInstead={noop} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows only a cancel button while processing (the button owns the stage label)", async () => {
    const onCancel = vi.fn();
    render(<VoiceStatus stage="transcribing" onCancel={onCancel} onRetry={noop} onTypeInstead={noop} />);
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByText(voiceHe.transcribing)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: voiceHe.cancelProcessing }));
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("shows an alert with retry and type-instead when failed, without cancel", async () => {
    const onRetry = vi.fn();
    const onTypeInstead = vi.fn();
    render(<VoiceStatus stage="failed" onCancel={noop} onRetry={onRetry} onTypeInstead={onTypeInstead} />);
    expect(screen.getByRole("alert")).toHaveTextContent(voiceHe.transcriptionFailed);
    await userEvent.click(screen.getByRole("button", { name: voiceHe.retry }));
    await userEvent.click(screen.getByRole("button", { name: voiceHe.typeInstead }));
    expect(onRetry).toHaveBeenCalledTimes(1);
    expect(onTypeInstead).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: voiceHe.cancelProcessing })).toBeNull();
  });

  it("disables retry when disabled", () => {
    render(<VoiceStatus stage="failed" disabled onCancel={noop} onRetry={noop} onTypeInstead={noop} />);
    expect(screen.getByRole("button", { name: voiceHe.retry })).toBeDisabled();
  });
});
