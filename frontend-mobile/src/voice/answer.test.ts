import test from "node:test";
import assert from "node:assert/strict";
import { parseSpokenAnswer } from "./answer.ts";

test("yes with punctuation", () => assert.equal(parseSpokenAnswer("כן."), "yes"));
test("no with a polite word", () => assert.equal(parseSpokenAnswer("לא תודה"), "no"));
test("a full request is not an answer", () => assert.equal(parseSpokenAnswer("חפש חניה ליד הבימה"), null));
test("empty is not an answer", () => assert.equal(parseSpokenAnswer(""), null));
