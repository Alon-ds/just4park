import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import { ArrivalTimeField } from "./ArrivalTimeField";

// Hebrew strings come from the i18n module, so this file holds no Hebrew glyphs.
const ARRIVAL_LABEL = he.arrivalTime.arrival;
const RESTORE_AUTO_LABEL = he.arrivalTime.restoreAuto;

const BASE_PROPS = {
  departureAt: "2026-12-02T16:00",
  arrivalAt: "2026-12-02T16:30",
  arrivalIsManual: false,
  exitAt: "2026-12-02T18:00",
  exitTimeFixed: false,
  durationMinutes: 120,
  onDepartureChange: vi.fn(),
  onArrivalChange: vi.fn(),
  onExitChange: vi.fn(),
  onDurationChange: vi.fn(),
  onExitTimeModeChange: vi.fn(),
};

describe("ArrivalTimeField", () => {
  it("shows auto-calculated arrival with hint label when not manual", () => {
    render(<ArrivalTimeField {...BASE_PROPS} />);
    expect(screen.getByTestId("arrival-hint")).toHaveTextContent(he.arrivalTime.autoHint);
    expect(screen.queryByTestId("arrival-manual-hint")).not.toBeInTheDocument();
  });

  it("manual edit calls onArrivalChange with isManual=true", async () => {
    const user = userEvent.setup();
    const onArrivalChange = vi.fn();
    render(<ArrivalTimeField {...BASE_PROPS} onArrivalChange={onArrivalChange} />);
    const input = screen.getByLabelText(ARRIVAL_LABEL);
    await user.clear(input);
    await user.type(input, "2026-12-02T17:00");
    expect(onArrivalChange).toHaveBeenLastCalledWith(expect.any(String), true);
  });

  it("restore-auto button appears when arrivalIsManual=true and calls onArrivalChange with isManual=false", async () => {
    const user = userEvent.setup();
    const onArrivalChange = vi.fn();
    render(
      <ArrivalTimeField
        {...BASE_PROPS}
        arrivalIsManual={true}
        onArrivalChange={onArrivalChange}
      />,
    );
    const btn = screen.getByRole("button", { name: RESTORE_AUTO_LABEL });
    await user.click(btn);
    expect(onArrivalChange).toHaveBeenCalledWith(BASE_PROPS.arrivalAt, false);
  });

  it("manual mode hides the auto hint and shows the manual-override marker", () => {
    render(<ArrivalTimeField {...BASE_PROPS} arrivalIsManual={true} />);
    expect(screen.queryByTestId("arrival-hint")).not.toBeInTheDocument();
    expect(screen.getByTestId("arrival-manual-hint")).toHaveTextContent(
      he.arrivalTime.manualOverride,
    );
  });

  it("auto ETA update does not overwrite a manual arrival", () => {
    const onArrivalChange = vi.fn();
    const { rerender } = render(
      <ArrivalTimeField
        {...BASE_PROPS}
        arrivalIsManual={true}
        onArrivalChange={onArrivalChange}
      />,
    );
    rerender(
      <ArrivalTimeField
        {...BASE_PROPS}
        arrivalIsManual={true}
        onArrivalChange={onArrivalChange}
        etaSeconds={9999}
      />,
    );
    const input = screen.getByLabelText(ARRIVAL_LABEL);
    // Value stays the manual value; the ETA is never used to recompute it.
    expect((input as HTMLInputElement).value).toBe("2026-12-02T16:30");
    // An ETA change must not trigger any arrival callback while manual.
    expect(onArrivalChange).not.toHaveBeenCalled();
  });

  it("ETA changes in auto mode do not trigger callbacks inside the component", () => {
    const onArrivalChange = vi.fn();
    const { rerender } = render(
      <ArrivalTimeField {...BASE_PROPS} onArrivalChange={onArrivalChange} />,
    );
    rerender(
      <ArrivalTimeField
        {...BASE_PROPS}
        onArrivalChange={onArrivalChange}
        etaSeconds={600}
      />,
    );
    expect(onArrivalChange).not.toHaveBeenCalled();
  });
});
