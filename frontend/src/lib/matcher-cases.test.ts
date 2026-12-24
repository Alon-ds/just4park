/// <reference types="node" />
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { parseVoiceCommand, resolveTypedDestination } from "./voiceCommand";

interface Case { group: string; text: string; expect: string; web: "apply" | "suggest" | "resolver" }

const here = dirname(fileURLToPath(import.meta.url));
const file = resolve(here, "../../../services/ai_service/voice/matcher_cases.json");
// The frontend container mounts only ./frontend, so the file may be unreachable there.
const cases: Case[] = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : [];

/** As the voice panel sees it: a sentence that asks for parking. */
const asSpoken = (text: string) => (/חניה|parking/.test(text) ? text : `חניה ליד ${text}`);

// The same table is checked against the server matcher in tests/ai_service/test_voice_matcher_cases.py.
describe.skipIf(cases.length === 0)("the matcher agrees with the table shared with the server", () => {
  it.each(cases.filter((c) => c.web === "apply"))("applies $text", ({ text, expect: expected }) => {
    const typed = resolveTypedDestination(text);
    expect(typed && `landmark:${typed.place.id}`).toBe(expected);
    const spoken = parseVoiceCommand(asSpoken(text));
    expect(spoken.ok && `landmark:${spoken.place_id}`).toBe(expected);
  });

  it.each(cases.filter((c) => c.web === "suggest"))("offers a choice for $text", ({ text }) => {
    expect(resolveTypedDestination(text)).toBeNull();
    expect(parseVoiceCommand(asSpoken(text))).toMatchObject({ ok: false, reason: "ambiguous_destination" });
  });

  it.each(cases.filter((c) => c.web === "resolver"))("asks the server about $text", ({ text }) => {
    expect(resolveTypedDestination(text)).toBeNull();
    expect(parseVoiceCommand(asSpoken(text))).toMatchObject({
      ok: false, reason: "unknown_destination", destination_text: expect.any(String),
    });
  });
});
