import { existsSync, readFileSync } from "node:fs";
import { createHash } from "node:crypto";

const packageJson = JSON.parse(readFileSync("package.json", "utf8"));
const expected = packageJson.dependencies?.["maplibre-gl"];
const installed = JSON.parse(readFileSync("node_modules/maplibre-gl/package.json", "utf8")).version;
const lockHash = createHash("sha256").update(readFileSync("package-lock.json")).digest("hex");
const marker = existsSync("node_modules/.just4park-package-lock.sha256")
  ? readFileSync("node_modules/.just4park-package-lock.sha256", "utf8").trim()
  : "";

if (!existsSync("node_modules/maplibre-gl/dist/maplibre-gl.css")) throw new Error("MapLibre CSS is missing");
if (!existsSync("node_modules/maplibre-gl/dist/maplibre-gl.js")) throw new Error("MapLibre JS is missing");
if (!installed || !expected) throw new Error("MapLibre dependency is not installed or declared");
if (marker && marker !== lockHash) throw new Error("Dependency checksum marker is stale");
console.log(JSON.stringify({ expected, installed, lockHash, marker: marker || "not-written-yet" }));
