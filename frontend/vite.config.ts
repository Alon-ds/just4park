import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Each public prefix is proxied to its backend service with the prefix stripped,
// e.g. /api/lots/v1/lots/search -> http://localhost:8002/v1/lots/search.
// The production nginx uses the same prefixes.
const apiBasePort = Number(process.env.JUST4PARK_API_BASE_PORT ?? 8001);
const services: Record<string, number> = {
  "/api/users": apiBasePort,
  "/api/lots": apiBasePort + 1,
  "/api/marketplace": apiBasePort + 2,
  "/api/assistant": apiBasePort + 3,
  "/api/appeals": apiBasePort + 4,
  "/api/cv": apiBasePort + 5,
};

const proxy = Object.fromEntries(
  Object.entries(services).map(([prefix, port]) => [
    prefix,
    {
      target: `http://localhost:${port}`,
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
    exclude: ["e2e/**", "node_modules/**"],
    // Node ≥25 ships a broken built-in localStorage that shadows jsdom's.
    pool: "forks",
    poolOptions: {
      forks: {
        execArgv: ["--no-experimental-webstorage"],
      },
    },
  },
});
