import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  outputDir: "test-results/artifacts",
  reporter: [["html", { outputFolder: "test-results/report", open: "never" }]],
  retries: process.env.CI ? 1 : 0,
  // Every spec resets the shared stack, so parallel workers race each other.
  workers: 1,
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5173",
    // The live mic button breathes; without motion Playwright can click it as a person would.
    contextOptions: { reducedMotion: "reduce" },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
