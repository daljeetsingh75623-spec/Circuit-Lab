import { normalize } from "node:path";
import { existsSync } from "node:fs";
import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:5189";
const api = "http://127.0.0.1:18017/api";
const venv =
  process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python";
const python = existsSync("../backend/" + venv) ? normalize(venv) : "python";

export default defineConfig({
  testDir: "tests",
  use: { baseURL, channel: process.env.BROWSER_CHANNEL || undefined },
  webServer: [
    {
      cwd: "../backend",
      command:
        python +
        " -m uvicorn e2e_server:app --app-dir tests --host 127.0.0.1 --port 18017",
      url: api + "/health",
    },
    {
      command: process.env.TEST_BUILD
        ? "npm run build -- --outDir dist/e2e && npm run preview -- --outDir dist/e2e --port 5189"
        : "npm run dev -- --port 5189 --bypass-lock",
      env: { VITE_API_BASE_URL: api },
      url: baseURL,
    },
  ],
  timeout: 20000,
  expect: { timeout: 4000 },
});
