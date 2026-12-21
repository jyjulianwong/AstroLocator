import { defineConfig } from "@playwright/test";

// End-to-end against the real backend (uvicorn on :8000) and the Vite dev server (:5173,
// which proxies /v1). Only the geocoder is mocked in the tests, so they run offline.
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: "http://127.0.0.1:5173", viewport: { width: 1440, height: 900 } },
  webServer: [
    {
      command: "uv run --all-extras uvicorn astrolocator.server.app:app --port 8000",
      cwd: "..",
      url: "http://127.0.0.1:8000/v1/health",
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
});
