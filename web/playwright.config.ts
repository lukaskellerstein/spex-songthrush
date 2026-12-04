import { defineConfig } from "@playwright/test";

// Runs against the started system: docker compose up, then npm run e2e
export default defineConfig({
  testDir: "e2e",
  timeout: 20000,
  use: { baseURL: process.env.GATEWAY_URL ?? "http://127.0.0.1:8080" },
});
