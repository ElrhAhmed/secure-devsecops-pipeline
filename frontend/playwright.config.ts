import { defineConfig, devices } from "@playwright/test";

const python = process.env.PYTHON ?? ".venv/bin/python";

export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results",
  use: { baseURL: "http://localhost:8100", channel: "chrome", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: devices["Desktop Chrome"] },
    { name: "phone", use: { ...devices["Pixel 7"], colorScheme: "dark" } },
  ],
  webServer: { command: `${python} -m uvicorn app.main:app --port 8100`, cwd: "..", port: 8100 },
});
