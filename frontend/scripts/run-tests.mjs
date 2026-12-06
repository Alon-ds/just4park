import { execSync } from "node:child_process";

const nodeVersion = parseInt(process.versions.node, 10);
const existing = process.env.NODE_OPTIONS || "";
const extra = nodeVersion >= 25 ? " --no-experimental-webstorage" : "";
const nodeOptions = (existing + extra).trim();

const env = { ...process.env };
if (nodeOptions) env.NODE_OPTIONS = nodeOptions;

try {
  execSync("npx vitest run", { env, stdio: "inherit" });
} catch (e) {
  process.exit(e.status || 1);
}
