import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./vitest.setup.ts"],
    // Heavy MUI tests take ~2s alone but can pass 5s when every file runs in parallel (the pre-commit run),
    // and the shared CI runners are several times slower.
    testTimeout: process.env.CI ? 60_000 : 15_000,
    coverage: {
      include: ["src/**"],
      // Test helpers are exercised by the tests themselves, not tested on their own.
      exclude: ["src/test-utils/**", "src/**/*.test.{ts,tsx}"],
      thresholds: { 100: true },
    },
  },
});
