import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const here = (relative: string) => fileURLToPath(new URL(relative, import.meta.url));
const mobileDir = here("../../../frontend-mobile/src/lib/voice");

// The mobile app keeps generated copies of the pure voice modules. Run `npm run sync:voice` in
// frontend-mobile after changing places.ts or voiceCommand.ts.
describe.skipIf(!existsSync(mobileDir))("mobile voice modules", () => {
  it.each(["places.ts", "voiceCommand.ts"])("%s matches the web original", (file) => {
    const original = readFileSync(here(`./${file}`), "utf8");
    const copy = readFileSync(`${mobileDir}/${file}`, "utf8");
    const [header, ...rest] = copy.split("\n");
    expect(header).toContain("GENERATED COPY");
    expect(rest.join("\n")).toBe(original);
  });
});
