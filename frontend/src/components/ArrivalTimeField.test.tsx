import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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

  it("manual edit calls onArrivalChange with isManual=true and the full local time", () => {
    const onArrivalChange = vi.fn();
    render(<ArrivalTimeField {...BASE_PROPS} onArrivalChange={onArrivalChange} />);
    const input = screen.getByLabelText(ARRIVAL_LABEL);
    fireEvent.change(input, { target: { value: "17:00" } });
    expect(onArrivalChange).toHaveBeenLastCalledWith("2026-12-02T17:00", true);
    fireEvent.change(input, { target: { value: "" } });
    expect(onArrivalChange).toHaveBeenLastCalledWith("", true);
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
    expect((input as HTMLInputElement).value).toBe("16:30");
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

  it("does not call an arrival calculated before a drive time is known", () => {
    render(<ArrivalTimeField {...BASE_PROPS} arrivalAt={BASE_PROPS.departureAt} />);
    expect(screen.getByTestId("arrival-hint")).toHaveTextContent(he.arrivalTime.notCalculated);
    expect(screen.getByTestId("arrival-hint")).not.toHaveTextContent(he.arrivalTime.autoHint);
  });

  it("mentions traffic only when the route source includes it", () => {
    const { rerender } = render(<ArrivalTimeField {...BASE_PROPS} etaSeconds={1500} etaSource="amazon_location_routes_v2" />);
    expect(screen.getByTestId("driving-duration")).toHaveTextContent(he.arrivalTime.trafficDrivingDuration(25));
    rerender(<ArrivalTimeField {...BASE_PROPS} etaSeconds={1500} etaSource="mock" />);
    expect(screen.getByTestId("driving-duration").textContent).toBe(he.arrivalTime.drivingDuration(25));
  });
});

describe("ArrivalTimeField time of day", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T14:00:00Z")); // 16:00 in Jerusalem
  });
  afterEach(() => vi.useRealTimers());

  it("shows hours only, with no date anywhere", () => {
    const { container } = render(<ArrivalTimeField {...BASE_PROPS} />);
    expect(screen.getByLabelText(he.arrivalTime.departure)).toHaveValue("16:00");
    expect(screen.getByLabelText(ARRIVAL_LABEL)).toHaveValue("16:30");
    expect(container.innerHTML).not.toContain("2026");
    expect(screen.queryByText(he.arrivalTime.tomorrow)).not.toBeInTheDocument();
  });

  it("adds the date to a picked departure hour, tomorrow when it has passed", () => {
    const onDepartureChange = vi.fn();
    render(<ArrivalTimeField {...BASE_PROPS} onDepartureChange={onDepartureChange} />);
    const input = screen.getByLabelText(he.arrivalTime.departure);
    fireEvent.change(input, { target: { value: "18:15" } });
    expect(onDepartureChange).toHaveBeenLastCalledWith("2026-12-02T18:15");
    fireEvent.change(input, { target: { value: "08:15" } });
    expect(onDepartureChange).toHaveBeenLastCalledWith("2026-12-03T08:15");
    fireEvent.change(input, { target: { value: "" } });
    expect(onDepartureChange).toHaveBeenCalledTimes(2);
  });

  it("tags an arrival after midnight, and both times when leaving tomorrow", () => {
    const { rerender } = render(<ArrivalTimeField {...BASE_PROPS} departureAt="2026-12-02T23:50" arrivalAt="2026-12-03T00:10" />);
    expect(screen.getAllByText(he.arrivalTime.tomorrow)).toHaveLength(1);
    expect(screen.getByLabelText(ARRIVAL_LABEL)).toHaveAccessibleDescription(expect.stringContaining(he.arrivalTime.tomorrow));
    rerender(<ArrivalTimeField {...BASE_PROPS} departureAt="2026-12-03T08:00" arrivalAt="2026-12-03T08:20" />);
    expect(screen.getAllByText(he.arrivalTime.tomorrow)).toHaveLength(2);
    rerender(<ArrivalTimeField {...BASE_PROPS} departureAt="2026-12-03T23:50" arrivalAt="2026-12-04T00:10" />);
    expect(screen.getByText(he.arrivalTime.dayAfter)).toBeInTheDocument();
  });

  it("marks leaving now as a pressed choice", async () => {
    const onDepartNow = vi.fn();
    const { rerender } = render(<ArrivalTimeField {...BASE_PROPS} departNow onDepartNow={onDepartNow} />);
    const now = screen.getByRole("button", { name: he.arrivalTime.departNow });
    expect(now).toHaveAttribute("aria-pressed", "true");
    rerender(<ArrivalTimeField {...BASE_PROPS} departNow={false} onDepartNow={onDepartNow} />);
    expect(now).toHaveAttribute("aria-pressed", "false");
    await userEvent.setup().click(now);
    expect(onDepartNow).toHaveBeenCalledOnce();
  });
});
