import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import type { GeoResult } from "../lib/geolocation";
import { OriginSelector } from "./OriginSelector";

const locate = vi.hoisted(() => vi.fn());
const navigationReadiness = vi.hoisted(() => vi.fn());
vi.mock("../lib/geolocation", () => ({
  getCurrentPosition: () => locate(),
  getGeoDiagnostics: () => Promise.resolve(null),
  isGeoError: () => false,
}));
vi.mock("../lib/savedLocations", () => ({ listSavedLocations: () => [] }));
vi.mock("../api/services", () => ({
  lotsApi: { navigationReadiness: () => navigationReadiness() },
}));

describe("OriginSelector", () => {
  navigationReadiness.mockResolvedValue({
    enabled: false,
    region_configured: true,
    sdk_client_initializable: false,
    provider_call_made: false,
  });
  it("ignores a GPS response arriving after the user chooses map selection", async () => {
    let resolve!: (result: GeoResult) => void;
    locate.mockReturnValueOnce(new Promise<GeoResult>((done) => { resolve = done; }));
    const user = userEvent.setup();
    const onChange = vi.fn();
    const onChooseMap = vi.fn();
    render(<OriginSelector value={null} onChange={onChange} onChooseMap={onChooseMap} mapPicking={false} />);
    await user.click(screen.getByRole("button", { name: he.origin.currentLocation }));
    await user.click(screen.getByRole("button", { name: he.origin.mapPin }));
    expect(onChooseMap).toHaveBeenCalledOnce();
    await act(async () => {
      resolve({ lat: 32.1, lon: 34.8, accuracyM: 25, timestamp: 1 } as GeoResult);
    });
    expect(onChange).not.toHaveBeenCalled();
  });

  it("prevents another GPS request while a map origin is pending", () => {
    render(<OriginSelector value={null} onChange={vi.fn()} onChooseMap={vi.fn()} mapPicking />);
    expect(screen.getByRole("button", { name: he.origin.currentLocation })).toBeDisabled();
    expect(screen.getByRole("button", { name: he.origin.manual })).toBeDisabled();
  });
});
