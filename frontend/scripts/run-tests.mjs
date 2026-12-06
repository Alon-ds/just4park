import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { resolve } from "node:path";

const vitestBin = resolve("node_modules", ".bin", "vitest");
if (!existsSync(vitestBin)) {
  console.error("vitest not found at", vitestBin, "— run npm install first");
  process.exit(1);
}

const nodeVersion = parseInt(process.versions.node, 10);
const existing = process.env.NODE_OPTIONS || "";
const supportedFlags = nodeVersion >= 25 ? " --no-experimental-webstorage" : "";
const nodeOptions = (existing + supportedFlags).trim();

const env = { ...process.env };
if (nodeOptions) env.NODE_OPTIONS = nodeOptions;

const args = ["run", ...process.argv.slice(2)];
const child = spawn(vitestBin, args, { env, stdio: "inherit" });

child.on("error", (err) => {
  console.error("failed to start vitest:", err.message);
  process.exit(1);
});

child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
  } else {
    process.exit(code ?? 1);
  }
});
