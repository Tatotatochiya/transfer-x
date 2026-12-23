import { defineConfig, devices } from "@playwright/test";

// Each size has its own clubs, agent and player (backend/scripts/
// seed_browser_test.py), so the two run side by side.
export default defineConfig({
  testDir: "./tests",
  outputDir: "./results/run",
  reporter: "list",
  forbidOnly: !!process.env.CI,
  // No retries: a transfer can't be replayed from the middle, and a failure
  // that goes away on its own is still worth reading.
  retries: 0,
  workers: 2,
  timeout: 240_000,
  expect: { timeout: 15_000 },
  use: {
    baseURL: "http://localhost:5173",
    actionTimeout: 15_000,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "phone", use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 } } },
  ],
});
