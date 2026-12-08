import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Each public prefix is proxied to its backend service with the prefix stripped,
// e.g. /api/lots/v1/lots/search -> http://localhost:8002/v1/lots/search.
// The production nginx uses the same prefixes.
const services: Record<string, number> = {
  "/api/users": 8001,
  "/api/lots": 8002,
  "/api/marketplace": 8003,
  "/api/assistant": 8004,
  "/api/appeals": 8005,
  "/api/cv": 8006,
};

// Local integration previews may point at an isolated service set (for example
// 18101-18106) without changing the default developer or production ports.
const backendPortOffset = Number(process.env.J4P_BACKEND_PORT_OFFSET ?? "0");
if (!Number.isInteger(backendPortOffset) || backendPortOffset < 0 || backendPortOffset > 20_000) {
  throw new Error("J4P_BACKEND_PORT_OFFSET must be an integer between 0 and 20000");
}

const proxy = Object.fromEntries(
  Object.entries(services).map(([prefix, port]) => [
    prefix,
    {
      target: `http://127.0.0.1:${port + backendPortOffset}`,
      changeOrigin: false,
      rewrite: (path: string) => path.slice(prefix.length),
    },
  ]),
);

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    exclude: ["e2e/**", "node_modules/**", "scripts/**"],
    pool: "forks",
  },
});
