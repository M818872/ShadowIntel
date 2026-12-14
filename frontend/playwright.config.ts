import { defineConfig } from "@playwright/test";
import { randomBytes } from "node:crypto";
process.env.E2E_PASSWORD ??= randomBytes(24).toString("hex");
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  timeout: 45000,
  expect: { timeout: 9000 },
  use: {
    actionTimeout: 8000,
    baseURL: "http://127.0.0.1:5179",
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
  },
  webServer: {
    command: "cd .. && python -m tests.browser_server",
    url: "http://127.0.0.1:5179/health",
    reuseExistingServer: false,
    stderr: "pipe",
  },
});
