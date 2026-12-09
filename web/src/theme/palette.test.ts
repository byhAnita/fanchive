import { describe, expect, it } from "vitest";
import css from "../styles/global.css?raw";
import { PACK } from "../pack";
import { contrast, fitContrast, mix, parseHex } from "./contrast";
import {
  MIN_TEXT,
  PLATFORM_COLORS,
  SCHEMES,
  UNKNOWN_PLATFORM,
  idolVariables,
  platformColor,
  platformVariables,
  textOn,
  textShade,
} from "./palette";
import type { Scheme } from "./palette";

const SCHEME_NAMES: Scheme[] = ["light", "dark"];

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
});

describe("palette", () => {
  it("makes the pack colour legible as text in both schemes", () => {
    for (const scheme of SCHEME_NAMES) {
      const shade = textShade(PACK.theme.color, scheme);
      expect(contrast(shade, SCHEMES[scheme].bg)).toBeGreaterThanOrEqual(MIN_TEXT);
    }
  });

  it("keeps the pack colour itself in dark mode, where it already passes (DESIGN 9.1)", () => {
    expect(textShade("#FF8D25", "dark")).toBe("#FF8D25");
    expect(textShade("#FF8D25", "light")).not.toBe("#FF8D25");
  });

  it("puts dark ink on the tangerine fill and white on a dark fill", () => {
    expect(textOn("#FF8D25")).toBe(SCHEMES.light.ink);
    expect(textOn("#2B4C7E")).toBe("#FFFFFF");
    expect(contrast(textOn(PACK.theme.color), PACK.theme.color)).toBeGreaterThanOrEqual(MIN_TEXT);
  });

  it("makes every platform colour legible in both schemes", () => {
    for (const platform of [...Object.keys(PLATFORM_COLORS), "not_a_platform"]) {
      for (const scheme of SCHEME_NAMES) {
        expect(contrast(platformColor(platform, scheme), SCHEMES[scheme].bg)).toBeGreaterThanOrEqual(
          MIN_TEXT,
        );
      }
    }
  });

  it("keeps the sketch colours in light mode and lightens them for dark (DESIGN 9.2 7b)", () => {
    expect(platformColor("weibo", "light")).toBe("#1E7B72");
    expect(platformColor("sina_blog", "light")).toBe("#2B4C7E");
    expect(platformColor("weibo", "dark")).not.toBe("#1E7B72");
    expect(platformColor("sina_blog", "dark")).not.toBe("#2B4C7E");
  });

  it("shows an unknown platform in grey, not in another platform's colour", () => {
    expect(platformColor("not_a_platform", "light")).toBe(textShade(UNKNOWN_PLATFORM, "light"));
    expect(Object.values(PLATFORM_COLORS)).not.toContain(platformColor("not_a_platform", "light"));
  });

  it("gives each idol variable the contrast its use needs", () => {
    const vars = idolVariables(PACK.theme.color);
    expect(vars["--idol"]).toBe(PACK.theme.color);
    expect(contrast(vars["--on-idol"]!, PACK.theme.color)).toBeGreaterThanOrEqual(MIN_TEXT);
    for (const scheme of SCHEME_NAMES) {
      const shade = vars[`--idol-text-${scheme}`]!;
      expect(contrast(shade, SCHEMES[scheme].bg), scheme).toBeGreaterThanOrEqual(MIN_TEXT);
    }
  });

  it("names the CSS variables global.css and the components read", () => {
    expect(Object.keys(idolVariables("#FF8D25")).sort()).toEqual(
      ["--idol", "--idol-text-dark", "--idol-text-light", "--on-idol"].sort(),
    );
    expect(platformVariables("weibo")).toEqual({
      "--src-light": platformColor("weibo", "light"),
      "--src-dark": platformColor("weibo", "dark"),
    });
  });
});

describe("global.css", () => {
  function block(scheme: Scheme): string {
    const start = css.indexOf(`:root[data-scheme="${scheme}"]`);
    expect(start).toBeGreaterThanOrEqual(0);
    return css.slice(start, css.indexOf("}", start));
  }

  it("uses the scheme grounds and inks palette.ts computes against", () => {
    for (const scheme of SCHEME_NAMES) {
      const text = block(scheme);
      expect(text).toContain(`--bg: ${SCHEMES[scheme].bg};`);
      expect(text).toContain(`--ink: ${SCHEMES[scheme].ink};`);
    }
  });

  it("reads the idol text shade that matches each scheme", () => {
    expect(block("light")).toContain("--idol-text: var(--idol-text-light);");
    expect(block("dark")).toContain("--idol-text: var(--idol-text-dark);");
  });
});
