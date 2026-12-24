import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  define: { __DEV__: "true" },
  test: { environment: "node", include: ["src/**/*.test.ts"], exclude: ["src/voice/**", "src/api/lot.test.ts", "node_modules/**"] },
});
