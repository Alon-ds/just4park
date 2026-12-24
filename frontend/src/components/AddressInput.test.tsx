import { act, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import { voiceHe } from "../lib/voice";
import { AddressInput } from "./AddressInput";

const resolveSpy = vi.fn();
vi.mock("../api/services", () => ({
  voiceApi: { resolve: (...args: unknown[]) => resolveSpy(...args) },
}));

// Hebrew test strings are written as Unicode escapes (repo rule: English-only source).
const DIZN = "\u05d3\u05d9\u05d6\u05e0"; // substring of the Dizengoff name
const DIZENGOFF_NAME = "\u05db\u05d9\u05db\u05e8 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3"; // "Dizengoff Circle"
const DIZENGOFF_RE = /\u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3/;

describe("AddressInput", () => {
  it("selects the active option with the keyboard and exposes its accessible ID", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    const input = screen.getByRole("combobox");
    await user.type(input, DIZN);
    await user.keyboard("{ArrowDown}");
    const option = screen.getByRole("option", { selected: true });
    expect(input).toHaveAttribute("aria-activedescendant", option.id);
    await user.keyboard("{Enter}");
    expect(onChange).toHaveBeenLastCalledWith(DIZENGOFF_NAME, { lat: 32.0777, lon: 34.7745 });
    expect(input).toHaveAttribute("aria-expanded", "false");
  });

  it("dismisses suggestions without resolving an address on Escape", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    const input = screen.getByRole("combobox");
    await user.type(input, DIZN);
    await user.keyboard("{ArrowDown}{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(input).not.toHaveAttribute("aria-activedescendant");
    expect(onChange).toHaveBeenLastCalledWith(DIZN, null);
  });


  it("shows dropdown suggestions when the user types a known place substring", async () => {
    const user = userEvent.setup();
    render(<AddressInput value="" onChange={vi.fn()} />);
    await user.type(screen.getByRole("combobox"), DIZN);
    expect(screen.getByText(DIZENGOFF_RE)).toBeInTheDocument();
  });

  it("calls onChange with coords when a suggestion is selected", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    await user.type(screen.getByRole("combobox"), DIZN);
    await user.click(screen.getByText(DIZENGOFF_RE));
    expect(onChange).toHaveBeenLastCalledWith(DIZENGOFF_NAME, { lat: 32.0777, lon: 34.7745 });
  });

  it("calls onChange with null coords when the user clears the field", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value={DIZENGOFF_NAME} onChange={onChange} />);
    await user.clear(screen.getByRole("combobox"));
    expect(onChange).toHaveBeenLastCalledWith("", null);
  });

  it("shows Hebrew labels when the user searches in English and returns coordinates only on selection", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    await user.type(screen.getByRole("combobox"), "ichilov");
    expect(screen.getByText(/\u05d1\u05d9\u05ea \u05d7\u05d5\u05dc\u05d9\u05dd \u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1/)).toBeInTheDocument();
    expect(onChange).toHaveBeenLastCalledWith("ichilov", null);
    await user.click(screen.getByRole("option"));
    expect(onChange).toHaveBeenLastCalledWith(
      "\u05d1\u05d9\u05ea \u05d7\u05d5\u05dc\u05d9\u05dd \u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1",
      { lat: 32.080381, lon: 34.790155 },
    );
  });

  it("keeps coordinates null for an unknown destination", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    await user.type(screen.getByRole("combobox"), "unknown place");
    expect(screen.queryByRole("option")).not.toBeInTheDocument();
    expect(onChange).toHaveBeenLastCalledWith("unknown place", null);
  });

  it("selects a Hebrew suggestion with the keyboard in RTL", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    const input = screen.getByRole("combobox");
    expect(input).toHaveAttribute("dir", "rtl");
    await user.type(input, "ichilov");
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("option", { selected: true })).toHaveTextContent(/\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1/);
    await user.keyboard("{Enter}");
    expect(onChange).toHaveBeenLastCalledWith(
      "\u05d1\u05d9\u05ea \u05d7\u05d5\u05dc\u05d9\u05dd \u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1",
      { lat: 32.080381, lon: 34.790155 },
    );
  });

  it("reopens suggestions with ArrowDown after Escape", async () => {
    const user = userEvent.setup();
    render(<AddressInput value="" onChange={vi.fn()} />);
    const input = screen.getByRole("combobox");
    await user.type(input, "ichilov");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    expect(screen.getByRole("option", { selected: true })).toHaveTextContent(/\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1/);
  });
});

describe("AddressInput autoResolve", () => {
  const DIZENGOFF = { lat: 32.0777, lon: 34.7745 };
  const onChange = vi.fn();

  beforeEach(() => {
    vi.useFakeTimers();
    onChange.mockReset();
    resolveSpy.mockReset().mockRejectedValue(new Error("503"));
  });
  afterEach(() => vi.useRealTimers());

  /** Controlled like SearchPage: the parent owns the label and the coordinates. */
  function Harness({ autoResolve = true, external = "Map point" }: { autoResolve?: boolean; external?: string }) {
    const [dest, setDest] = useState<{ label: string; coords: { lat: number; lon: number } | null }>({ label: "", coords: null });
    return (
      <>
        <AddressInput
          value={dest.label}
          confirmed={dest.coords !== null}
          autoResolve={autoResolve}
          onChange={(label, coords) => { onChange(label, coords); setDest({ label, coords }); }}
        />
        <output data-testid="coords">{JSON.stringify(dest.coords)}</output>
        <button type="button" onClick={() => setDest({ label: external, coords: { lat: 1, lon: 2 } })}>external</button>
      </>
    );
  }
  const input = () => screen.getByRole("combobox") as HTMLInputElement;
  const type = (text: string) => fireEvent.change(input(), { target: { value: text } });
  const pause = (ms = 400) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  const enter = () => act(async () => { fireEvent.keyDown(input(), { key: "Enter" }); });
  const change = () => screen.queryByRole("button", { name: new RegExp(he.search.changeDestination) });
  const resolution = (over: object = {}) => ({
    status: "resolved", label: "בוגרשוב, תל אביב", latitude: 32.0761, longitude: 34.7698, source: "geocoded",
    spoken_as: null, distance_to_landmark_m: null, confidence: "high", confirm_recommended: false, candidates: [], request_id: "r", ...over,
  });

  it("applies a typed place by default after a short pause", async () => {
    render(<Harness />);
    fireEvent.focus(input());
    type("חניה ליד כיכר דיזנגוף");
    expect(onChange).toHaveBeenLastCalledWith("חניה ליד כיכר דיזנגוף", null);
    await pause();
    expect(onChange).toHaveBeenLastCalledWith(DIZENGOFF_NAME, DIZENGOFF);
    expect(input()).toHaveValue(DIZENGOFF_NAME);
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(change()).toBeInTheDocument();
    expect(resolveSpy).not.toHaveBeenCalled();
  });

  it("applies immediately on Enter and on leaving the field", async () => {
    const { unmount } = render(<Harness />);
    type("כיכר דיזנגוף");
    await enter();
    expect(onChange).toHaveBeenLastCalledWith(DIZENGOFF_NAME, DIZENGOFF);
    unmount();
    onChange.mockReset();
    render(<Harness />);
    type("כיכר דיזנגוף");
    fireEvent.blur(input());
    expect(onChange).toHaveBeenLastCalledWith(DIZENGOFF_NAME, DIZENGOFF);
  });

  it("lets the driver change the destination and keeps it until something is typed", async () => {
    render(<Harness />);
    type("כיכר דיזנגוף");
    await pause();
    onChange.mockReset();
    fireEvent.click(change()!);
    expect(input()).toHaveFocus();
    expect(change()).not.toBeInTheDocument();
    expect(screen.getAllByRole("option").length).toBeGreaterThan(5);
    expect(onChange).not.toHaveBeenCalled();
    type("ש");
    expect(onChange).toHaveBeenLastCalledWith("ש", null);
  });

  describe.each([
    ["voice", DIZENGOFF_NAME],
    ["the map", he.search.pickOnMap],
    ["swapping origin and destination", he.origin.currentLocation],
  ])("with a destination set by %s", (_source, external) => {
    it.each([
      ["leaving the field", () => fireEvent.blur(input())],
      ["Enter", () => fireEvent.keyDown(input(), { key: "Enter" })],
      ["Escape", () => fireEvent.keyDown(input(), { key: "Escape" })],
    ])("keeps its own coordinates after change and %s", async (_how, leave) => {
      render(<Harness external={external} />);
      fireEvent.click(screen.getByText("external"));
      fireEvent.click(change()!);
      await act(async () => { leave(); });
      expect(change()).toBeInTheDocument();
      expect(input()).toHaveValue(external);
      expect(screen.getByTestId("coords")).toHaveTextContent('{"lat":1,"lon":2}');
      expect(onChange).not.toHaveBeenCalled();
      expect(resolveSpy).not.toHaveBeenCalled();
    });
  });

  it("never looks up a label the driver did not type", async () => {
    render(<AddressInput autoResolve value={he.search.pickOnMap} onChange={onChange} />);
    fireEvent.focus(input());
    await enter();
    fireEvent.blur(input());
    expect(resolveSpy).not.toHaveBeenCalled();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("goes back to editing when the driver types over the chosen place", async () => {
    render(<Harness />);
    type("כיכר דיזנגוף");
    await pause();
    type("משהו אחר");
    expect(onChange).toHaveBeenLastCalledWith("משהו אחר", null);
    expect(change()).not.toBeInTheDocument();
  });

  it("does not rewrite part of a name on a pause, only once the driver is done", async () => {
    render(<Harness />);
    fireEvent.focus(input());
    type("דיזנגוף");
    await pause(1000);
    expect(input()).toHaveValue("דיזנגוף");
    expect(onChange).toHaveBeenLastCalledWith("דיזנגוף", null);
    await enter();
    expect(input()).toHaveValue("כיכר דיזנגוף");
    expect(change()).toBeInTheDocument();
  });

  it("keeps the driver's words when they continue after a pause", async () => {
    render(<Harness />);
    type("דיזנגוף");
    await pause();
    type(`${input().value} סנטר`);
    expect(input()).toHaveValue("דיזנגוף סנטר");
    fireEvent.blur(input());
    expect(resolveSpy).toHaveBeenCalledWith("דיזנגוף סנטר", expect.any(AbortSignal), undefined);
  });

  it("gives back the typed words when they continue after a full name was applied", async () => {
    render(<Harness />);
    type("עזריאלי");
    await pause();
    expect(input()).toHaveValue("מרכז עזריאלי");
    type(`${input().value} חולון`);
    expect(input()).toHaveValue("עזריאלי חולון");
    expect(onChange).toHaveBeenLastCalledWith("עזריאלי חולון", null);
  });

  it("does not take the list away while the driver is choosing from it", async () => {
    render(<Harness />);
    fireEvent.focus(input());
    type("דיזנגוף");
    fireEvent.keyDown(input(), { key: "ArrowDown" });
    await pause();
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    expect(onChange).toHaveBeenLastCalledWith("דיזנגוף", null);
  });

  it("keeps the old behaviour without autoResolve", async () => {
    render(<Harness autoResolve={false} />);
    fireEvent.focus(input());
    type("כיכר דיזנגוף");
    await pause(1000);
    fireEvent.blur(input());
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenLastCalledWith("כיכר דיזנגוף", null);
    expect(change()).not.toBeInTheDocument();
    expect(resolveSpy).not.toHaveBeenCalled();
  });

  it("asks the resolver for a street that is not curated, only once the driver is done", async () => {
    resolveSpy.mockResolvedValue(resolution());
    render(<Harness />);
    type("חניה ליד בוגרשוב");
    await pause();
    expect(resolveSpy).not.toHaveBeenCalled();
    await enter();
    expect(resolveSpy).toHaveBeenCalledWith("בוגרשוב", expect.any(AbortSignal), undefined);
    expect(onChange).toHaveBeenLastCalledWith("בוגרשוב, תל אביב", { lat: 32.0761, lon: 34.7698 });
    expect(change()).toBeInTheDocument();
  });

  it("says so when the resolver moved the destination to a nearby landmark", async () => {
    resolveSpy.mockResolvedValue(resolution({ label: DIZENGOFF_NAME, latitude: 32.0777, longitude: 34.7745, source: "snapped", spoken_as: "בוגרשוב" }));
    render(<Harness />);
    type("בוגרשוב");
    await enter();
    expect(screen.getByText(voiceHe.snapped("בוגרשוב", DIZENGOFF_NAME))).toBeInTheDocument();
  });

  it("applies a low-confidence guess by default and says what it chose", async () => {
    resolveSpy.mockResolvedValue(resolution({ confidence: "low" }));
    render(<Harness />);
    type("בוגרשוב 955");
    await enter();
    expect(onChange).toHaveBeenLastCalledWith("בוגרשוב, תל אביב", { lat: 32.0761, lon: 34.7698 });
    expect(screen.getByText(voiceHe.snapped("בוגרשוב 955", "בוגרשוב, תל אביב"))).toBeInTheDocument();
    expect(screen.queryByText(he.search.didYouMean("בוגרשוב, תל אביב"))).not.toBeInTheDocument();
    expect(change()).toBeInTheDocument();
  });

  it("offers the other places of the same name, and the way back", async () => {
    resolveSpy.mockResolvedValue(resolution({ confidence: "low", candidates: [{ label: "בוגרשוב, חולון", latitude: 32.02, longitude: 34.77 }] }));
    render(<Harness />);
    type("בוגרשוב");
    await enter();
    expect(screen.getByText(voiceHe.notThis)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "בוגרשוב, חולון" }));
    expect(onChange).toHaveBeenLastCalledWith("בוגרשוב, חולון", { lat: 32.02, lon: 34.77 });
    expect(change()).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "בוגרשוב, תל אביב" }));
    expect(onChange).toHaveBeenLastCalledWith("בוגרשוב, תל אביב", { lat: 32.0761, lon: 34.7698 });
    type("אלנבי");
    expect(screen.queryByText(voiceHe.notThis)).not.toBeInTheDocument();
  });

  it("passes the driver's position to the resolver", async () => {
    resolveSpy.mockResolvedValue(resolution());
    render(<AddressInput autoResolve value="" near={{ lat: 32.1, lon: 34.8 }} onChange={onChange} />);
    type("בוגרשוב");
    await enter();
    expect(resolveSpy).toHaveBeenCalledWith("בוגרשוב", expect.any(AbortSignal), { lat: 32.1, lon: 34.8 });
  });

  it("asks before using a place in another city than the one that was named", async () => {
    resolveSpy.mockResolvedValue(resolution({ confidence: "low", confirm_recommended: true }));
    render(<Harness />);
    type("בוגרשו");
    await enter();
    expect(onChange).toHaveBeenLastCalledWith("בוגרשו", null);
    expect(screen.getByText(he.search.didYouMean("בוגרשוב, תל אביב"))).toBeInTheDocument();
    // Leaving the field for the button must not restart the lookup and remove the question.
    fireEvent.blur(input());
    expect(resolveSpy).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: he.common.yes }));
    expect(onChange).toHaveBeenLastCalledWith("בוגרשוב, תל אביב", { lat: 32.0761, lon: 34.7698 });
  });

  it("lets the driver decline such a place", async () => {
    resolveSpy.mockResolvedValue(resolution({ confidence: "low", confirm_recommended: true }));
    render(<Harness />);
    type("בוגרשו");
    await enter();
    fireEvent.click(change()!);
    expect(screen.queryByText(he.search.didYouMean("בוגרשוב, תל אביב"))).not.toBeInTheDocument();
    expect(input()).toHaveFocus();
    expect(onChange).toHaveBeenLastCalledWith("בוגרשו", null);
  });

  it("announces the lookup and its result politely", async () => {
    let answer!: (value: unknown) => void;
    resolveSpy.mockReturnValueOnce(new Promise((resolve) => { answer = resolve; }));
    render(<Harness />);
    const status = screen.getByTestId("destination-status");
    expect(status).toHaveAttribute("aria-live", "polite");
    type("בוגרשוב");
    await enter();
    expect(status).toHaveTextContent(he.search.searching);
    await act(async () => answer(resolution()));
    expect(status).toHaveTextContent(he.search.destinationSet("בוגרשוב, תל אביב"));
  });

  it("ignores a response for text that was replaced", async () => {
    let answer!: (value: unknown) => void;
    resolveSpy.mockReturnValueOnce(new Promise((resolve) => { answer = resolve; }));
    render(<Harness />);
    type("בוגרשוב");
    await enter();
    const signal = resolveSpy.mock.calls[0][1] as AbortSignal;
    type("אלנבי");
    expect(signal.aborted).toBe(true);
    await act(async () => answer(resolution()));
    expect(onChange).toHaveBeenLastCalledWith("אלנבי", null);
  });

  it("ignores a response after the destination was set elsewhere, and aborts on unmount", async () => {
    let answer!: (value: unknown) => void;
    resolveSpy.mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    const { unmount } = render(<Harness />);
    type("בוגרשוב");
    await enter();
    fireEvent.click(screen.getByText("external"));
    await act(async () => answer(resolution()));
    expect(input()).toHaveValue("Map point");
    type("אלנבי");
    await enter();
    const signal = resolveSpy.mock.calls[1][1] as AbortSignal;
    unmount();
    expect(signal.aborted).toBe(true);
  });

  it("stays quiet when the resolver is unavailable or finds nothing", async () => {
    render(<Harness />);
    type("רחוב לא קיים");
    await enter();
    expect(onChange).toHaveBeenLastCalledWith("רחוב לא קיים", null);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    resolveSpy.mockResolvedValue(resolution({ status: "out_of_area", label: null, latitude: null, longitude: null }));
    await enter();
    expect(screen.getByText(voiceHe.outOfArea)).toBeInTheDocument();
  });

  it("offers but never applies a place whose name is only part of the text", async () => {
    render(<Harness />);
    fireEvent.focus(input());
    type("עזריאלי חולון");
    await pause();
    expect(screen.getByRole("option")).toHaveTextContent("מרכז עזריאלי");
    await enter();
    expect(resolveSpy).toHaveBeenCalledWith("עזריאלי חולון", expect.any(AbortSignal), undefined);
    expect(onChange).toHaveBeenLastCalledWith("עזריאלי חולון", null);
    expect(change()).not.toBeInTheDocument();
  });

  describe("when several places fit what was typed", () => {
    const ambiguous = {
      request_id: "r", status: "ambiguous", label: "הרצל 5", latitude: null, longitude: null, source: null,
      spoken_as: null, distance_to_landmark_m: null, confidence: "low",
      candidates: [
        { label: "הרצל 5, רמת גן", latitude: 32.08, longitude: 34.81 },
        { label: "הרצל 5, רמת גן", latitude: 32.09, longitude: 34.82 },
      ],
    };

    it("offers them as suggestions and applies the one that is clicked", async () => {
      resolveSpy.mockResolvedValue(ambiguous);
      render(<Harness />);
      fireEvent.focus(input());
      type("הרצל 5 רמת גן");
      await enter();
      expect(screen.getByText(voiceHe.pickOne)).toBeInTheDocument();
      expect(screen.queryByText(he.search.noSuggestions)).not.toBeInTheDocument();
      expect(onChange).toHaveBeenLastCalledWith("הרצל 5 רמת גן", null);
      fireEvent.click(screen.getAllByRole("option")[1]);
      expect(onChange).toHaveBeenLastCalledWith("הרצל 5, רמת גן", { lat: 32.09, lon: 34.82 });
      expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
      expect(change()).toBeInTheDocument();
    });

    it("offers them after leaving the field too, until something else is typed", async () => {
      resolveSpy.mockResolvedValue(ambiguous);
      render(<Harness />);
      fireEvent.focus(input());
      type("הרצל 5 רמת גן");
      fireEvent.blur(input());
      await pause(0);
      expect(screen.getAllByRole("option")).toHaveLength(2);
      type("הר הצופים");
      expect(screen.queryByRole("option")).not.toBeInTheDocument();
      expect(screen.queryByText(voiceHe.pickOne)).not.toBeInTheDocument();
    });

    it("lets the keyboard choose one", async () => {
      resolveSpy.mockResolvedValue(ambiguous);
      render(<Harness />);
      fireEvent.focus(input());
      type("הרצל 5 רמת גן");
      await enter();
      fireEvent.keyDown(input(), { key: "ArrowDown" });
      await enter();
      expect(onChange).toHaveBeenLastCalledWith("הרצל 5, רמת גן", { lat: 32.08, lon: 34.81 });
    });
  });

  it("never sends a blocked request or very short text to the resolver", async () => {
    render(<Harness />);
    type("בטל חניה ליד בוגרשוב");
    await enter();
    type("בו");
    await enter();
    expect(resolveSpy).not.toHaveBeenCalled();
  });
});
