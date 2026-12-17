// Copies the pure voice-command modules from the web app so both apps parse speech identically.
// A test in frontend/src/lib/voiceMobileSync.test.ts fails when the copies drift.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const files = ["places.ts", "voiceCommand.ts"];
mkdirSync(join(root, "src/lib/voice"), { recursive: true });
for (const file of files) {
  const original = readFileSync(join(root, "../frontend/src/lib", file), "utf8");
  const header = `// GENERATED COPY of frontend/src/lib/${file}. Do not edit; run "npm run sync:voice" after changing the original.\n`;
  writeFileSync(join(root, "src/lib/voice", file), header + original);
  console.log(`synced ${file}`);
}
