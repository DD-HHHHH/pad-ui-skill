import { defineConfig } from "@playwright/test";
import { options } from "./tools/browser.mjs";

export default defineConfig({
  testDir: "tests",
  testMatch: "**/*.spec.mjs",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5173",
    browserName: "chromium",
    launchOptions: options(),
    viewport: { width: 1440, height: 1050 },
    locale: "zh-CN",
  },
  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --strictPort",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: false,
  },
});
