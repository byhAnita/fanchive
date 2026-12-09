import { describe, expect, it } from "vitest";
import en from "./en.json";
import zh from "./zh.json";
import { format, placeholders, translate } from "./messages";

describe("messages", () => {
  it("en has exactly the keys of zh", () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(zh).sort());
  });

  it("has no empty string in either language", () => {
    for (const table of [zh, en]) {
      for (const [key, value] of Object.entries(table)) {
        expect(value.trim(), key).not.toBe("");
      }
    }
  });

  it("uses the same placeholders in both languages", () => {
    for (const key of Object.keys(zh) as (keyof typeof zh)[]) {
      expect(placeholders(en[key]), key).toEqual(placeholders(zh[key]));
    }
  });
});

describe("format", () => {
  it("fills every placeholder", () => {
    expect(format("{from}-{to} ({n})", { from: 2011, to: 2017, n: 0 })).toBe("2011-2017 (0)");
  });

  it("fails loudly on a missing parameter instead of showing the braces", () => {
    expect(() => format("{year} x", {})).toThrow(/year/);
    expect(() => format("{year x", { year: 1 })).toThrow();
  });

  it("translates by language", () => {
    expect(translate("en", "header.about")).toBe(en["header.about"]);
    expect(translate("zh", "header.about")).toBe(zh["header.about"]);
  });
});
