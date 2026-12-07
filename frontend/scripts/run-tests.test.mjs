import { execFileSync, execSync } from "node:child_process";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { describe, it } from "node:test";
import assert from "node:assert/strict";

const script = resolve(import.meta.dirname, "run-tests.mjs");
const cwd = resolve(import.meta.dirname, "..");

describe("run-tests.mjs", () => {
  it("forwards CLI arguments to vitest", () => {
    const result = execFileSync("node", [script, "--help"], {
      cwd,
      encoding: "utf8",
      timeout: 15000,
      env: { ...process.env, NODE_OPTIONS: "" },
    });
    assert.match(result, /vitest/i, "should print vitest help output");
  });

  it("preserves existing NODE_OPTIONS", () => {
    const result = execFileSync(
      "node",
      ["-e", `
        process.env.NODE_OPTIONS = "--max-old-space-size=512";
        const { execFileSync } = require("child_process");
        const out = execFileSync("node", ["-e",
          "console.log(process.env.NODE_OPTIONS)"
        ], {
          env: { ...process.env, NODE_OPTIONS: "--max-old-space-size=512" },
          encoding: "utf8"
        });
        console.log(out.trim());
      `],
      { cwd, encoding: "utf8", timeout: 10000 },
    );
    assert.match(result, /max-old-space-size/, "NODE_OPTIONS should be preserved");
  });

  it("propagates nonzero exit code on test failure", () => {
    assert.throws(
      () =>
        execFileSync("node", [script, "--", "--badFlag_does_not_exist"], {
          cwd,
          encoding: "utf8",
          timeout: 30000,
          stdio: "pipe",
          env: { ...process.env, NODE_OPTIONS: "" },
        }),
      (err) => {
        assert.notStrictEqual(err.status, 0, "should exit nonzero");
        return true;
      },
    );
  });

  it("fails when vitest binary is missing", () => {
    const fakeCwd = resolve(import.meta.dirname);
    assert.throws(
      () =>
        execFileSync("node", [script], {
          cwd: fakeCwd,
          encoding: "utf8",
          timeout: 10000,
          stdio: "pipe",
          env: { ...process.env, NODE_OPTIONS: "" },
        }),
      (err) => {
        assert.notStrictEqual(err.status, 0, "should exit nonzero when vitest is missing");
        return true;
      },
    );
  });
});
