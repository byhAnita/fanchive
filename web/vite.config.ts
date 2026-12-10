import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";
import pack from "./src/generated/pack.json" with { type: "json" };
import { pwaHeadPlugin, pwaOptions } from "./src/pwa/config.ts";
import { themePlugin } from "./src/theme/vitePlugin.ts";

// The dev and preview servers forward /api to `fanchive serve`, so local work
// needs no CORS setup (DESIGN 9.2 7b). A deployed build is either API mode
// (VITE_API_BASE) or static mode (VITE_STATIC_DATA, DESIGN 11.2), never both;
// pages.yml refuses a deploy with neither.
const proxy = { "/api": "http://127.0.0.1:8000" };

/** Refuses a build that sets both modes; config.env holds the loaded VITE_ values. */
export function modeGuard(): Plugin {
  return {
    name: "fanchive-mode-guard",
    configResolved(config) {
      if (config.env.VITE_API_BASE && config.env.VITE_STATIC_DATA) {
        throw new Error("set VITE_API_BASE (API mode) or VITE_STATIC_DATA (static mode), not both");
      }
    },
  };
}

export default defineConfig({
  plugins: [modeGuard(), react(), themePlugin(), pwaHeadPlugin(pack), VitePWA(pwaOptions(pack))],
  server: { proxy },
  preview: { proxy },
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
