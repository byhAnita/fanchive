import { describe, expect, it } from "vitest";
import pack from "../generated/pack.json";
import { schemeColors } from "../theme/palette";
import { ICON_FILES, NETWORK_ONLY_PATHS, PRECACHE_TYPES, pwaHeadTags, pwaOptions, webManifest } from "./config";
import { iconSvg } from "./icon";
import committedSvg from "../../public/icons/icon.svg?raw";
import record from "../../public/icons/icons.json";

/** Served paths of the files actually present in public/icons/. */
const PRESENT = new Set(
  Object.keys(import.meta.glob("../../public/icons/*", { query: "?url", eager: true })).map((path) =>
    path.replace("../../public/", ""),
  ),
);

async function sha256(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

const light = schemeColors(pack.theme.color, "light");
const dark = schemeColors(pack.theme.color, "dark");

describe("webManifest", () => {
  const manifest = webManifest(pack);

  it("is named Fanchive, on the home screen too, and launches standalone", () => {
    expect(manifest.name).toBe("Fanchive");
    expect(manifest.short_name).toBe("Fanchive");
    expect(manifest.display).toBe("standalone");
  });

  it("leaves start_url, scope and id to the plugin, which uses the base path", () => {
    expect(manifest).not.toHaveProperty("start_url");
    expect(manifest).not.toHaveProperty("scope");
    expect(manifest).not.toHaveProperty("id");
  });

  it("takes its colours from the derived light ground, not the raw pack colour", () => {
    expect(manifest.theme_color).toBe(light.bg);
    expect(manifest.background_color).toBe(light.bg);
    expect(manifest.theme_color).not.toBe(pack.theme.color);
  });

  it("lists only icons that exist, with a 512 maskable one", () => {
    const icons = manifest.icons ?? [];
    for (const icon of icons) {
      // relative, so it resolves under the base path (DESIGN 11)
      expect(PRESENT).toContain(icon.src);
    }
    expect(icons.some((i) => i.purpose === "maskable" && i.sizes === "512x512")).toBe(true);
    expect(icons.some((i) => i.purpose === "any" && i.sizes === "192x192")).toBe(true);
  });
});

describe("pwaOptions", () => {
  const options = pwaOptions(pack);

  it("keeps every /api path away from the cached shell", () => {
    const denied = (path: string) => NETWORK_ONLY_PATHS.some((re) => re.test(path));
    expect(options.workbox?.navigateFallbackDenylist).toBe(NETWORK_ONLY_PATHS);
    expect(denied("/api")).toBe(true);
    expect(denied("/api/search?all=x")).toBe(true);
    expect(denied("/search")).toBe(false);
    expect(denied("/apiary")).toBe(false);
    expect(denied("/d/api")).toBe(false);
  });

  it("caches no API answer and waits for the next launch to update", () => {
    expect(options.workbox?.runtimeCaching).toEqual([]);
    expect(options.registerType).toBe("prompt");
    expect(options.workbox?.navigateFallback).toBe("index.html");
  });

  it("precaches the shell and every icon file", () => {
    expect(options.workbox?.globPatterns).toEqual([`**/*.{${PRECACHE_TYPES.join(",")}}`]);
    const shipped = [...Object.values(ICON_FILES), "index.html", "a.js", "a.css"];
    for (const file of shipped) {
      expect(PRECACHE_TYPES).toContain(file.split(".").pop());
    }
    for (const file of Object.values(ICON_FILES)) {
      expect(PRESENT).toContain(file);
    }
  });
});

describe("pwaHeadTags", () => {
  it("gives each system scheme its own ground as the status-bar colour", () => {
    const metas = pwaHeadTags(pack, "/").filter((t) => t.tag === "meta");
    expect(metas.map((t) => [t.attrs?.media, t.attrs?.content])).toEqual([
      ["(prefers-color-scheme: light)", light.bg],
      ["(prefers-color-scheme: dark)", dark.bg],
    ]);
  });

  it("points iOS at the rendered 180 px icon, under the base path", () => {
    const link = pwaHeadTags(pack, "/fanchive/").find((t) => t.tag === "link");
    expect(link?.attrs?.rel).toBe("apple-touch-icon");
    expect(link?.attrs?.href).toBe(`/fanchive/${ICON_FILES.apple}`);
    expect((record.files as Record<string, number>)["apple-touch-icon.png"]).toBe(180);
  });
});

describe("app icon", () => {
  it("is the SVG the pack colour gives today (rerun `npm run icons` when this fails)", () => {
    expect(committedSvg).toBe(iconSvg(pack.theme.color, pack.theme.icon));
  });

  it("has PNGs rendered from that SVG (rerun `npm run icons` when this fails)", async () => {
    expect(record.svg_sha256).toBe(await sha256(committedSvg));
    for (const name of Object.keys(record.files)) {
      expect(PRESENT).toContain(`icons/${name}`);
    }
  });

  it("draws the cover gradient with the flake colour, glyph inside the safe circle", () => {
    const svg = iconSvg(pack.theme.color, "snowflake");
    expect(svg).toContain(`stop-color="${light.coverFrom}"`);
    expect(svg).toContain(`stop-color="${light.coverTo}"`);
    expect(svg).toContain(`stroke="${light.flake}"`);
    const scale = Number(/scale\(([\d.]+)\)/.exec(svg)?.[1]);
    // arm tip plus half the stroke, scaled, must stay inside 40% of 512
    expect(scale * (10.5 + 0.8)).toBeLessThanOrEqual(0.4 * 512);
    expect(scale * (10.5 + 0.8)).toBeGreaterThan(0.25 * 512);
  });

  it("refuses an icon it has no drawing for", () => {
    expect(() => iconSvg(pack.theme.color, "pear")).toThrow(/pear/);
  });
});
