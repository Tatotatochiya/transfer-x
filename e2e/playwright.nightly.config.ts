import { defineConfig } from "@playwright/test";

import base from "./playwright.config";

// The nightly run (docs/feature_spec/daily-qa-agent, scripts/nightly-qa.sh).
// The pull request check uses playwright.config.ts and never runs these.
export default defineConfig(base, {
  testDir: "./nightly",
  outputDir: "./results/nightly",
  fullyParallel: true,
  workers: Number(process.env.NIGHTLY_WORKERS) || 3,
  // One test is one person's whole visit.
  timeout: 15 * 60_000,
  globalTimeout: 28 * 60_000,
});
