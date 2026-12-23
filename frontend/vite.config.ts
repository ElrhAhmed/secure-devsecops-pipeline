import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const BACKEND = process.env.BACKEND_URL ?? "http://localhost:8000";

export default defineConfig(({ command }) => ({
  // FastAPI serves the build under /static. The dev server uses the page addresses.
  base: command === "build" ? "/static/" : "/",
  plugins: [react()],
  build: {
    outDir: "../app/static",
    emptyOutDir: true,
    // The content policy allows files from this origin only.
    assetsInlineLimit: 0,
  },
  server: {
    // The Host header stays as the browser sent it, so the Origin check passes.
    proxy: { "/api": { target: BACKEND, changeOrigin: false } },
  },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
}));
