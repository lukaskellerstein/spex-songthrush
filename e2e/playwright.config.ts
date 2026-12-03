import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: ".",
  testMatch: ["tests/**/*.spec.ts"],
  workers: 1,
  fullyParallel: false,
  timeout: 60_000,
  use: { baseURL: process.env.SONGTHRUSH_URL ?? "http://localhost:8080", locale: "cs-CZ" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] }, testMatch: ["tests/phone*.spec.ts", "tests/us4*.spec.ts"] },
  ],
});
