// @vitest-environment node
// Builds the real app under /fanchive/, as the GitHub Pages workflow does
// (DESIGN 11), and checks the built files rather than the config that makes
// them: a root-absolute URL anywhere would 404 on Pages.
import type { OutputAsset, OutputChunk, RolldownOutput } from "rolldown";
import { build } from "vite";
import { describe, expect, it } from "vitest";

const BASE = "/fanchive/";
const ORIGIN = "https://example.test";

type Output = (OutputAsset | OutputChunk)[];

function text(output: Output, fileName: string): string {
  const file = output.find((f) => f.fileName === fileName);
  if (!file) throw new Error(`${fileName} not in the build output`);
  return file.type === "asset" ? String(file.source) : file.code;
}

/** Every src/href in the HTML that points at this site, resolved as a browser would from a deep link. */
function localUrls(html: string, pageUrl: string): string[] {
  const found = [...html.matchAll(/\b(?:src|href)="([^"]*)"/g)].map((m) => m[1] ?? "");
  return found
    .map((value) => new URL(value, pageUrl))
    .filter((url) => url.origin === ORIGIN)
    .map((url) => url.pathname);
}

describe(`a build with base ${BASE}`, async () => {
  const result = (await build({
    configFile: "vite.config.ts",
    base: BASE,
    logLevel: "silent",
    build: { outDir: "node_modules/.cache/fanchive-base-build", emptyOutDir: true },
  })) as RolldownOutput | RolldownOutput[];
  const output: Output = (Array.isArray(result) ? result : [result]).flatMap((r) => r.output);

  it("links only to files under the base, even from a deep link", () => {
    const html = text(output, "index.html");
    const urls = localUrls(html, `${ORIGIN}${BASE}d/123`);
    expect(urls.length).toBeGreaterThan(3);
    for (const path of urls) {
      expect(path).toMatch(new RegExp(`^${BASE}[^/]`));
    }
    expect(urls).toContain(`${BASE}icons/apple-touch-icon.png`);
    expect(urls).toContain(`${BASE}manifest.webmanifest`);
  });

  it("has a manifest that starts, scopes and finds its icons under the base", () => {
    const manifestUrl = `${ORIGIN}${BASE}manifest.webmanifest`;
    const manifest = JSON.parse(text(output, "manifest.webmanifest")) as {
      start_url: string;
      scope: string;
      icons: { src: string }[];
    };
    expect(manifest.start_url).toBe(BASE);
    expect(manifest.scope).toBe(BASE);
    for (const icon of manifest.icons) {
      expect(new URL(icon.src, manifestUrl).pathname).toMatch(new RegExp(`^${BASE}icons/`));
    }
  });

  it("registers the service worker under the base, scoped to it", () => {
    const register = text(output, "registerSW.js");
    expect(register).toContain(`register('${BASE}sw.js', { scope: '${BASE}' })`);
  });
}, 120_000);
