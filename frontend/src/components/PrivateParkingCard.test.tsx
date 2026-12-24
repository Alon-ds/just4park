import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import { PrivateParkingCard } from "./PrivateParkingCard";

describe("PrivateParkingCard", () => {
  it("explains what is missing and never asks for the location by itself", () => {
    const onUseLocation = vi.fn();
    render(<PrivateParkingCard onUseLocation={onUseLocation} onUseDeparture={vi.fn()} />);
    expect(screen.getByRole("heading", { name: he.search.listingsHeading })).toBeInTheDocument();
    expect(screen.getByText("כדי לבדוק חניות פרטיות צריך לדעת מתי תגיע")).toBeInTheDocument();
    expect(onUseLocation).not.toHaveBeenCalled();
  });

  it("shows a loading state and ignores a second press while locating", async () => {
    let finish!: (v: string | null) => void;
    const onUseLocation = vi.fn(() => new Promise<string | null>((r) => { finish = r; }));
    const user = userEvent.setup();
    render(<PrivateParkingCard onUseLocation={onUseLocation} onUseDeparture={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "השתמש במיקום שלי" }));
    const loading = screen.getByRole("button", { name: he.origin.locating });
    expect(loading).toBeDisabled();
    expect(loading).toHaveAttribute("aria-busy", "true");
    await user.click(loading);
    expect(onUseLocation).toHaveBeenCalledTimes(1);
    finish(null);
    expect(await screen.findByRole("button", { name: "השתמש במיקום שלי" })).toBeEnabled();
  });

  it("shows why the location failed and keeps the other way to confirm", async () => {
    const onUseDeparture = vi.fn();
    const user = userEvent.setup();
    render(<PrivateParkingCard onUseLocation={() => Promise.resolve(he.origin.permissionDenied)} onUseDeparture={onUseDeparture} />);
    await user.click(screen.getByRole("button", { name: "השתמש במיקום שלי" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(he.origin.permissionDenied);
    await user.click(screen.getByRole("button", { name: "אשר שעת הגעה = שעת יציאה" }));
    expect(onUseDeparture).toHaveBeenCalledTimes(1);
  });
});
