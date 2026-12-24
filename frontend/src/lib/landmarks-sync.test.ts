/// <reference types="node" />
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { PLACES } from "./places";

const here = dirname(fileURLToPath(import.meta.url));
const file = resolve(here, "../../../services/ai_service/voice/landmarks.json");

// The frontend container mounts only ./frontend, so the file may be unreachable there.
describe("landmarks.json stays in sync with PLACES", () => {
  it.skipIf(!existsSync(file))("matches ids, names, coordinates and aliases in order", () => {
    const server = JSON.parse(readFileSync(file, "utf8")) as Array<{ id: string; name: string; lat: number; lon: number; aliases?: string[] }>;
    const norm = (x: { id: string; name: string; lat: number; lon: number; aliases?: string[] }) => ({ id: x.id, name: x.name, lat: x.lat, lon: x.lon, aliases: x.aliases ?? [] });
    expect(server.map(norm)).toEqual(PLACES.map(norm));
  });
});
