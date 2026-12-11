import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Each public prefix is proxied to its backend service with the prefix stripped,
// e.g. /api/lots/v1/lots/search -> http://127.0.0.1:8002/v1/lots/search.
// The production nginx uses the same prefixes.
const servicePort = (envName: string, fallback: number) => {
  const configured = process.env[envName];
  if (configured === undefined || configured === "") return fallback;
  const value = Number(configured);
  if (!Number.isInteger(value) || value < 1 || value > 65_535) {
    throw new Error(`${envName} must be a TCP port between 1 and 65535`);
  }
  return value;
};

const services: Record<string, { name: string; port: number }> = {
  "/api/users": { name: "user-service", port: servicePort("J4P_USERS_BACKEND_PORT", 8001) },
  "/api/lots": { name: "public-lots-service", port: 8002 },
  "/api/marketplace": { name: "marketplace-service", port: 8003 },
  "/api/assistant": { name: "ai-service", port: 8004 },
  "/api/appeals": { name: "appeals-service", port: servicePort("J4P_APPEALS_BACKEND_PORT", 8005) },
  "/api/cv": { name: "cv-edge-service", port: 8006 },
};

// Docker frontend containers use Compose DNS; host-run previews use loopback.
const useDockerDns = process.env.J4P_PROXY_USE_DOCKER_DNS === "true";
const backendPortOffset = Number(process.env.J4P_BACKEND_PORT_OFFSET ?? "0");
if (!Number.isInteger(backendPortOffset) || backendPortOffset < 0 || backendPortOffset > 20_000) {
  throw new Error("J4P_BACKEND_PORT_OFFSET must be an integer between 0 and 20000");
}

const proxy = Object.fromEntries(
  Object.entries(services).map(([prefix, port]) => [
    prefix,
    {
      target: `http://${useDockerDns ? port.name : "127.0.0.1"}:${port.port + backendPortOffset}`,
      changeOrigin: false,
      rewrite: (path: string) => path.slice(prefix.length),
    },
  ]),
);

export default defineConfig({
  plugins: [react()],
  server: { host: "0.0.0.0", port: 5199, strictPort: true, proxy },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    exclude: ["e2e/**", "node_modules/**", "scripts/**"],
    pool: "forks",
  },
});
