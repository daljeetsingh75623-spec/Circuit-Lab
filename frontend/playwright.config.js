import { defineConfig } from "@playwright/test";
const baseURL = "http://127.0.0.1:5189";
export default defineConfig({
  testDir: "tests",
  use: { baseURL, channel: process.env.BROWSER_CHANNEL || undefined },
  webServer: {
    command: process.env.TEST_BUILD
      ? "npm run preview -- --port 5189"
      : "npm run dev -- --port 5189",
    url: baseURL,
  },
  timeout: 20000,
  expect: { timeout: 4000 },
});
