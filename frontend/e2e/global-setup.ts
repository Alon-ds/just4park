import { execSync } from "node:child_process";

export default function globalSetup() {
  const run = (cmd: string) => {
    try {
      return execSync(cmd, { encoding: "utf-8" }).trim();
    } catch {
      return "unknown";
    }
  };
  const branch = run("git rev-parse --abbrev-ref HEAD");
  const commit = run("git rev-parse --short HEAD");
  const cwd = process.cwd();
  const baseURL = process.env.PLAYWRIGHT_BASE_URL || "http://localhost:5173";

  console.log("\n--- Playwright Environment ---");
  console.log(`Branch:  ${branch}`);
  console.log(`Commit:  ${commit}`);
  console.log(`CWD:     ${cwd}`);
  console.log(`BaseURL: ${baseURL}`);
  console.log("------------------------------\n");
}
