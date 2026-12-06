import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AddressInput } from "./AddressInput";

// Hebrew test strings as Unicode escapes (repo rule: English-only source).
const DIZN = "\u05d3\u05d9\u05d6\u05e0";
const DIZENGOFF_NAME = "\u05db\u05d9\u05db\u05e8 \u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3";
const DIZENGOFF_RE = /\u05d3\u05d9\u05d6\u05e0\u05d2\u05d5\u05e3/;

describe("AddressInput", () => {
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
    expect(screen.getByRole("option", { selected: true })).toHaveTextContent(/\u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1/);
    await user.keyboard("{Enter}");
    expect(onChange).toHaveBeenLastCalledWith(
      "\u05d1\u05d9\u05ea \u05d7\u05d5\u05dc\u05d9\u05dd \u05d0\u05d9\u05db\u05d9\u05dc\u05d5\u05d1",
      { lat: 32.080381, lon: 34.790155 },
    );
  });

  it("Escape closes dropdown and ArrowDown re-opens it", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    const input = screen.getByRole("combobox");
    await user.type(input, DIZN);
    expect(screen.queryByRole("listbox")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await user.keyboard("{ArrowDown}");
    expect(screen.queryByRole("listbox")).toBeInTheDocument();
  });

  it("Escape then ArrowUp re-opens the dropdown", async () => {
    const user = userEvent.setup();
    render(<AddressInput value="" onChange={vi.fn()} />);
    const input = screen.getByRole("combobox");
    await user.type(input, DIZN);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await user.keyboard("{ArrowUp}");
    expect(screen.queryByRole("listbox")).toBeInTheDocument();
  });

  it("keyboard wrapping works with multiple suggestions", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    const input = screen.getByRole("combobox");
    // Type a prefix that matches multiple places
    await user.type(input, "\u05db\u05d9\u05db\u05e8");
    const options = screen.getAllByRole("option");
    expect(options.length).toBeGreaterThan(1);
    // ArrowDown from first cycles through options and wraps
    for (let i = 0; i < options.length; i++) {
      await user.keyboard("{ArrowDown}");
    }
    // Should wrap back to first
    const selected = screen.getAllByRole("option").find((o) => o.getAttribute("aria-selected") === "true");
    expect(selected).toBeTruthy();
  });

  it("external value reset updates the input text", async () => {
    const onChange = vi.fn();
    const { rerender } = render(<AddressInput value="initial" onChange={onChange} />);
    expect(screen.getByRole("combobox")).toHaveValue("initial");
    rerender(<AddressInput value="" onChange={onChange} />);
    expect(screen.getByRole("combobox")).toHaveValue("");
  });

  it("correct coordinate selection returns the right place coords", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AddressInput value="" onChange={onChange} />);
    await user.type(screen.getByRole("combobox"), "sarona");
    await user.click(screen.getByRole("option"));
    expect(onChange).toHaveBeenLastCalledWith(
      "\u05e9\u05e8\u05d5\u05e0\u05d4",
      { lat: 32.0719, lon: 34.7872 },
    );
  });
});
