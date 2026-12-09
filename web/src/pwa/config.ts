// The web manifest, the service worker's Workbox options and the PWA head tags,
// all from pack.json (DESIGN 9.2 7d). Loaded by vite.config.ts through Node's
// module loader: imports carry extensions.
import type { HtmlTagDescriptor, Plugin } from "vite";
import type { ManifestOptions, VitePWAOptions } from "vite-plugin-pwa";
import { schemeColors } from "../theme/palette.ts";

/** The installed app's name and home-screen label: the project name (DESIGN 9.2 7d). */
export const APP_NAME = "Fanchive";

export interface PwaPack {
  theme: { color: string; icon: string };
}

/** Served paths of the rendered icons, under public/. */
export const ICON_FILES = {
  small: "icons/icon-192.png",
  large: "icons/icon-512.png",
  apple: "icons/apple-touch-icon.png",
} as const;

export function webManifest(pack: PwaPack): Partial<ManifestOptions> {
  const ground = schemeColors(pack.theme.color, "light").bg;
  return {
    id: "/",
    name: APP_NAME,
    short_name: APP_NAME,
    lang: "zh-CN",
    dir: "ltr",
    start_url: "/",
    scope: "/",
    display: "standalone",
    theme_color: ground,
    background_color: ground,
    icons: [
      { src: `/${ICON_FILES.small}`, sizes: "192x192", type: "image/png", purpose: "any" },
      { src: `/${ICON_FILES.large}`, sizes: "512x512", type: "image/png", purpose: "any" },
      { src: `/${ICON_FILES.large}`, sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}

/** File types the service worker precaches: the whole built shell (the plugin adds the manifest itself). */
export const PRECACHE_TYPES = ["html", "js", "css", "png", "svg"];

/** Navigations that must reach the network, never the cached app shell. */
export const NETWORK_ONLY_PATHS = [new RegExp("^/api(/|$)")];

export function pwaOptions(pack: PwaPack): Partial<VitePWAOptions> {
  return {
    // A new worker waits until every tab or the installed app is closed: no
    // reload under a reader, and no prompt UI (DESIGN 9.2 7d).
    registerType: "prompt",
    injectRegister: "script-defer",
    manifest: webManifest(pack),
    // public/ is copied into the build, so the glob below already precaches the
    // icons; this, includeAssets or "webmanifest" in the glob would list them twice.
    includeManifestIcons: false,
    devOptions: { enabled: false },
    workbox: {
      globPatterns: [`**/*.{${PRECACHE_TYPES.join(",")}}`],
      navigateFallback: "index.html",
      navigateFallbackDenylist: NETWORK_ONLY_PATHS,
      runtimeCaching: [],
      cleanupOutdatedCaches: true,
    },
  };
}

/** Status-bar colours per system scheme and the iOS home-screen icon. */
export function pwaHeadTags(pack: PwaPack): HtmlTagDescriptor[] {
  const meta = (scheme: "light" | "dark"): HtmlTagDescriptor => ({
    tag: "meta",
    attrs: {
      name: "theme-color",
      media: `(prefers-color-scheme: ${scheme})`,
      content: schemeColors(pack.theme.color, scheme).bg,
    },
    injectTo: "head",
  });
  return [
    meta("light"),
    meta("dark"),
    { tag: "link", attrs: { rel: "apple-touch-icon", href: `/${ICON_FILES.apple}` }, injectTo: "head" },
  ];
}

export function pwaHeadPlugin(pack: PwaPack): Plugin {
  return { name: "fanchive-pwa-head", transformIndexHtml: () => pwaHeadTags(pack) };
}
