import { describe, expect, it } from "vitest";
import { GLYPHS } from "./Glyph";

// The places that draw a glyph, found by scanning the source (not a hand list).
const SOURCES = import.meta.glob<string>(["../**/*.tsx", "!../**/*.test.tsx"], {
  query: "?raw",
  import: "default",
  eager: true,
});

/** Every glyph name a `<Glyph name=...>` can take, literal or in a conditional. */
function usedNames(): Set<string> {
  const used = new Set<string>();
  for (const text of Object.values(SOURCES)) {
    for (const m of text.matchAll(/<Glyph name=(\{[^}]*\}|"[^"]*")/g)) {
      for (const s of m[1]!.matchAll(/"([^"]*)"/g)) {
        used.add(s[1]!);
      }
    }
  }
  return used;
}

describe("glyph vocabulary (DESIGN 9.3)", () => {
  it("draws every glyph somewhere and names none that is missing", () => {
    expect(Object.keys(SOURCES).length).toBeGreaterThan(10);
    expect([...usedNames()].sort()).toEqual(Object.keys(GLYPHS).sort());
  });

  it("is one symbol per concept, none of them plain ASCII", () => {
    const segmenter = new Intl.Segmenter("en", { granularity: "grapheme" });
    for (const [name, glyph] of Object.entries(GLYPHS)) {
      expect([...segmenter.segment(glyph)], name).toHaveLength(1);
      expect(/^[\x20-\x7e]+$/.test(glyph), name).toBe(false);
    }
    expect(new Set(Object.values(GLYPHS)).size).toBe(Object.keys(GLYPHS).length);
  });
});
