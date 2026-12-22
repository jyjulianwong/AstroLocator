import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// `npm run dev` proxies the API to the local backend (uvicorn on :8000).
// The production build reads the API origin from VITE_API_BASE_URL.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: Object.fromEntries(
      ["/astrocartography/", "/agent/"].map((prefix) => [
        prefix,
        process.env.ASTRO_API_URL ?? "http://127.0.0.1:8000",
      ]),
    ),
  },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
