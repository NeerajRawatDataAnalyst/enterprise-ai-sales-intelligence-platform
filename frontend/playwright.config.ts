import { defineConfig } from "@playwright/test";

/** Runs against a live stack: start the API and `npm run dev` first (see docs/testing.md). */
export default defineConfig({
  testDir: "e2e", timeout: 90_000, workers: 1, reporter: "list",
  use: { baseURL: process.env.PORTAL_URL ?? "http://localhost:5173", viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1.2 /* screenshots come out at 1920 x 1080 */, channel: process.env.PLAYWRIGHT_CHANNEL, colorScheme: "light" },
});
