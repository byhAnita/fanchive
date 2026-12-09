import { describe, expect, it } from "vitest";
import type { HtmlTagDescriptor, Plugin } from "vite";
import viteConfig from "../../vite.config";
import { PACK } from "../pack";
import { contrast, fitContrast, mix, parseHex } from "./contrast";
import {
  MIN_COVER,
  MIN_FLAKE,
  MIN_LINE,
  MIN_MARK,
  MIN_TEXT,
  PLATFORM_COLORS,
  SCHEME_NAMES,
  UNKNOWN_PLATFORM,
  fitAll,
  schemeColors,
  schemeGrounds,
  schemeVariables,
  sourceColor,
  textOn,
  themeCss,
} from "./palette";
import { themePlugin, themeTags } from "./vitePlugin";

/** The pack colour plus colours a second pack might bring (DESIGN 9.2 7b colour pass). */
const PACK_COLORS = [PACK.theme.color, "#1E4DB7", "#2E8B57", "#FFF3A0", "#1A1A1A", "#C2185B"];

describe("contrast", () => {
  it("matches the WCAG reference values", () => {
    expect(contrast("#000000", "#FFFFFF")).toBeCloseTo(21, 5);
    expect(contrast("#FFFFFF", "#FFFFFF")).toBeCloseTo(1, 5);
    // #767676 is the classic lightest grey that passes 4.5:1 on white.
    expect(contrast("#767676", "#FFFFFF")).toBeGreaterThanOrEqual(4.5);
    expect(contrast("#777777", "#FFFFFF")).toBeLessThan(4.5);
  });

  it("is symmetric", () => {
    expect(contrast("#FF8D25", "#121214")).toBeCloseTo(contrast("#121214", "#FF8D25"), 10);
  });

  it("gives the values DESIGN 9.1 calculated for the pack colour", () => {
    expect(contrast("#FF8D25", "#FFFFFF")).toBeCloseTo(2.3, 1);
    expect(contrast("#FF8D25", "#121214")).toBeCloseTo(8.1, 1);
  });

  it("refuses anything but #RRGGBB", () => {
    expect(() => parseHex("#FFF")).toThrow();
    expect(() => parseHex("FF8D25")).toThrow();
    expect(parseHex("#ff8d25")).toEqual([255, 141, 37]);
  });

  it("mixes per channel", () => {
    expect(mix("#000000", "#FFFFFF", 0)).toBe("#000000");
    expect(mix("#000000", "#FFFFFF", 1)).toBe("#FFFFFF");
    expect(mix("#000000", "#FFFFFF", 0.5)).toBe("#808080");
  });

  it("fitContrast keeps a colour that already passes and stops at the first that does", () => {
    expect(fitContrast("#1A1A1A", "#FFFFFF", "#000000", 4.5)).toBe("#1A1A1A");
    const fitted = fitContrast("#FF8D25", "#FFFFFF", "#000000", 4.5);
    expect(contrast(fitted, "#FFFFFF")).toBeGreaterThanOrEqual(4.5);
    // one step less dark would not pass: the shade is the lightest that does
    const steps = [...Array(101).keys()].map((s) => mix("#FF8D25", "#000000", s / 100));
    const index = steps.indexOf(fitted);
    expect(index).toBeGreaterThan(0);
    expect(contrast(steps[index - 1]!, "#FFFFFF")).toBeLessThan(4.5);
  });

  it("fitAll passes on every ground, and one step less would fail on one of them", () => {
    const grounds = ["#FFFFFF", "#FFEBD9"];
    const fitted = fitAll("#FF8D25", grounds, "#000000", 4.5);
    for (const g of grounds) {
      expect(contrast(fitted, g)).toBeGreaterThanOrEqual(4.5);
    }
    // the darker ground decides: fitting to white alone stops earlier
    expect(fitted).not.toBe(fitContrast("#FF8D25", "#FFFFFF", "#000000", 4.5));
    const steps = [...Array(101).keys()].map((s) => mix("#FF8D25", "#000000", s / 100));
    const index = steps.indexOf(fitted);
    expect(index).toBeGreaterThan(0);
    expect(grounds.some((g) => contrast(steps[index - 1]!, g) < 4.5)).toBe(true);
  });
});

describe("scheme colours", () => {
  for (const idol of PACK_COLORS) {
    for (const scheme of SCHEME_NAMES) {
      describe(`${idol} ${scheme}`, () => {
        const c = schemeColors(idol, scheme);
        // the control tint is a ground too: chips and selected segments carry text (DESIGN 9.3)
        const grounds = { bg: c.bg, surface: c.surface, tint: c.tint };

        it("makes every text colour pass on every ground", () => {
          const texts = {
            ink: c.ink,
            muted: c.muted,
            idolText: c.idolText,
            unknownSource: c.unknownSource,
            danger: c.danger,
            ...c.sources,
          };
          for (const [name, color] of Object.entries(texts)) {
            // source colours are drawn on bg and surface only, never on a control tint
            const on = name in c.sources ? { bg: c.bg, surface: c.surface } : grounds;
            for (const [groundName, ground] of Object.entries(on)) {
              expect(contrast(color, ground), `${name} on ${groundName}`).toBeGreaterThanOrEqual(
                MIN_TEXT,
              );
            }
          }
        });

        it("makes the idol marks pass 3:1 on every ground", () => {
          for (const ground of Object.values(grounds)) {
            expect(contrast(c.idolMark, ground)).toBeGreaterThanOrEqual(MIN_MARK);
          }
        });

        it("keeps cover text at 5:1 at both ends of the gradient", () => {
          expect(contrast(c.onCover, c.coverFrom)).toBeGreaterThanOrEqual(MIN_COVER);
          expect(contrast(c.onCover, c.coverTo)).toBeGreaterThanOrEqual(MIN_COVER);
        });

        it("draws snowflakes that stand out from the cover", () => {
          expect(contrast(c.flake, c.coverFrom)).toBeGreaterThanOrEqual(MIN_FLAKE);
          expect(contrast(c.flake, c.coverTo)).toBeGreaterThanOrEqual(MIN_FLAKE);
        });

        it("puts legible text on the pack colour fill", () => {
          expect(contrast(c.onIdol, c.idol)).toBeGreaterThanOrEqual(MIN_TEXT);
        });

        it("tints the control ground away from the page ground (DESIGN 9.3)", () => {
          expect(c.tint).not.toBe(c.bg);
          expect(c.tint).not.toBe(c.surface);
        });

        it("draws control borders that show on bg and surface, as faint as allowed", () => {
          for (const ground of [c.bg, c.surface]) {
            expect(contrast(c.lineAccent, ground)).toBeGreaterThanOrEqual(MIN_LINE);
          }
          // one more step toward the ground would no longer show on one of them
          const fainter = mix(c.lineAccent, c.bg, 0.02);
          expect(Math.min(contrast(fainter, c.bg), contrast(fainter, c.surface))).toBeLessThan(
            MIN_LINE + 0.15,
          );
        });
      });
    }
  }

  it("tints the grounds toward the pack colour", () => {
    const [r, , b] = parseHex(schemeGrounds("#FF8D25", "light").bg);
    expect(r).toBeGreaterThan(b);
    const [r2, , b2] = parseHex(schemeGrounds("#1E4DB7", "light").bg);
    expect(b2).toBeGreaterThan(r2);
    const [r3, , b3] = parseHex(schemeGrounds("#FF8D25", "dark").bg);
    expect(r3).toBeGreaterThan(b3);
  });

  it("fills with the pack colour itself when its text already passes", () => {
    for (const scheme of SCHEME_NAMES) {
      expect(schemeColors("#FF8D25", scheme).idol).toBe("#FF8D25");
    }
    // mid-tone green: neither ink nor white reaches 4.5:1, so the fill moves
    expect(schemeColors("#2E8B57", "light").idol).not.toBe("#2E8B57");
  });

  it("draws white flakes on the light cover and pack-coloured ones on the dark (DESIGN 9.2)", () => {
    expect(schemeColors("#FF8D25", "light").flake).toBe("#FFFFFF");
    expect(schemeColors("#FF8D25", "dark").flake).toBe("#FF8D25");
  });

  it("is a gradient, not a flat band, for the pack colour", () => {
    for (const scheme of SCHEME_NAMES) {
      const c = schemeColors(PACK.theme.color, scheme);
      expect(c.coverTo, scheme).not.toBe(c.coverFrom);
    }
  });

  it("keeps the pack colour itself for dark-mode links, where it already passes (DESIGN 9.1)", () => {
    expect(schemeColors("#FF8D25", "dark").idolText).toBe("#FF8D25");
    expect(schemeColors("#FF8D25", "light").idolText).not.toBe("#FF8D25");
  });

  it("puts dark ink on the tangerine fill and white on a dark fill", () => {
    expect(textOn("#FF8D25")).not.toBe("#FFFFFF");
    expect(textOn("#2B4C7E")).toBe("#FFFFFF");
  });

  it("keeps the sketch source colours in light mode and lightens them for dark (DESIGN 9.2 7b)", () => {
    const light = schemeColors("#FF8D25", "light").sources;
    const dark = schemeColors("#FF8D25", "dark").sources;
    expect(Object.keys(light).sort()).toEqual(Object.keys(PLATFORM_COLORS).sort());
    expect(light.weibo).toBe(PLATFORM_COLORS.weibo);
    expect(light.sina_blog).toBe(PLATFORM_COLORS.sina_blog);
    expect(dark.weibo).not.toBe(PLATFORM_COLORS.weibo);
    expect(dark.sina_blog).not.toBe(PLATFORM_COLORS.sina_blog);
  });

  it("shows an unknown platform in grey, not in another platform's colour", () => {
    for (const scheme of SCHEME_NAMES) {
      const c = schemeColors("#FF8D25", scheme);
      const [r, g, b] = parseHex(c.unknownSource);
      expect(r === g && g === b, scheme).toBe(true);
      expect(Object.values(c.sources)).not.toContain(c.unknownSource);
    }
    expect(UNKNOWN_PLATFORM).toBe("#808080");
  });
});

describe("CSS variables", () => {
  it("names one variable per source and refuses names CSS cannot carry", () => {
    const vars = schemeVariables("#FF8D25", "light");
    expect(vars["--src-weibo"]).toBe(PLATFORM_COLORS.weibo);
    expect(vars["--src-sina_blog"]).toBe(PLATFORM_COLORS.sina_blog);
    expect(() => schemeVariables("#FF8D25", "light", { "a;b": "#123456" })).toThrow();
    expect(() => schemeVariables("#FF8D25", "light", { unknown: "#123456" })).toThrow();
  });

  it("falls back to the unknown colour in CSS for a platform without a variable", () => {
    expect(sourceColor("weibo")).toBe("var(--src-weibo, var(--src-unknown))");
    expect(sourceColor("a;color:red")).toBe("var(--src-unknown)");
    expect(sourceColor("")).toBe("var(--src-unknown)");
  });

  it("writes one rule per scheme with every variable of that scheme", () => {
    const css = themeCss("#FF8D25");
    for (const scheme of SCHEME_NAMES) {
      const start = css.indexOf(`:root[data-scheme="${scheme}"]{`);
      expect(start, scheme).toBeGreaterThanOrEqual(0);
      const rule = css.slice(start, css.indexOf("}", start));
      expect(rule).toContain(`color-scheme:${scheme};`);
      for (const [name, value] of Object.entries(schemeVariables("#FF8D25", scheme))) {
        expect(rule, `${scheme} ${name}`).toContain(`${name}:${value};`);
      }
    }
  });
});

describe("theme plugin", () => {
  it("puts the pack's theme into <head> as a style block", () => {
    const hook = themePlugin().transformIndexHtml as () => HtmlTagDescriptor[];
    expect(hook()).toEqual(themeTags(PACK.theme.color));
    const blue = themePlugin("#1E4DB7").transformIndexHtml as () => HtmlTagDescriptor[];
    expect(blue()[0]?.children).toBe(themeCss("#1E4DB7"));
    const [tag] = themeTags(PACK.theme.color);
    expect(tag?.tag).toBe("style");
    expect(tag?.injectTo).toBe("head");
    expect(tag?.children).toBe(themeCss(PACK.theme.color));
  });

  it("is in the Vite config, so dev and build both get it", () => {
    const plugins = (viteConfig.plugins ?? []).flat() as Plugin[];
    expect(plugins.map((p) => p.name)).toContain("fanchive-theme");
  });
});

describe("every var() in the CSS is defined", () => {
  const sources = import.meta.glob<string>(["../**/*.css", "../**/*.tsx", "!../**/*.test.tsx"], {
    query: "?raw",
    import: "default",
    eager: true,
  });

  it("finds the files it scans", () => {
    const names = Object.keys(sources);
    expect(names).toContain("../styles/global.css");
    expect(names).toContain("../home/Cover.module.css");
    expect(names.filter((n) => n.endsWith(".css")).length).toBeGreaterThan(5);
    for (const [name, text] of Object.entries(sources)) {
      expect(text.length, name).toBeGreaterThan(0);
    }
  });

  it("defines each one in a CSS file, the theme block or a component's inline style", () => {
    const defined = new Set<string>();
    for (const scheme of SCHEME_NAMES) {
      Object.keys(schemeVariables(PACK.theme.color, scheme)).forEach((n) => defined.add(n));
    }
    const used = new Set<string>();
    for (const [name, text] of Object.entries(sources)) {
      const declare = name.endsWith(".css") ? /(--[\w-]+)\s*:/g : /"(--[\w-]+)"/g;
      for (const m of text.matchAll(declare)) defined.add(m[1]!);
      if (name.endsWith(".css")) {
        for (const m of text.matchAll(/var\((--[\w-]+)/g)) used.add(m[1]!);
      }
    }
    expect(used.size).toBeGreaterThan(10);
    expect([...used].filter((n) => !defined.has(n))).toEqual([]);
  });
});
