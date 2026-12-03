import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: ".",
  testMatch: ["check.spec.ts"],
  workers: 1,
  timeout: 600_000,
  use: { baseURL: process.env.SONGTHRUSH_URL, locale: "cs-CZ", ...devices["Desktop Chrome"] },
});
