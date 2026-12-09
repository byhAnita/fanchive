import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { themePlugin } from "./src/theme/vitePlugin.ts";

// The dev server forwards /api to `fanchive serve`, so local work needs no CORS
// setup (DESIGN 9.2 7b). The production API address is VITE_API_BASE (Phase 2).
export default defineConfig({
  plugins: [react(), themePlugin()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
    },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/test/setup.ts"],
    // Vitest blanks CSS by default, ?raw included; palette.test.ts reads every
    // CSS file as raw text to check its var() names. Component imports stay blank.
    css: { include: [new RegExp("[.]css[?]raw")] },
    restoreMocks: true,
  },
});
