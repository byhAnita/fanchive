// The usage summary (DESIGN 10.1, "Session usage in the key panel"): an unknown
// figure stays unknown, never 0, and the cost total says what it is missing.
import { describe, expect, it } from "vitest";
import { summarize } from "./session";
import type { UsageEntry } from "./session";

function entry(overrides: Partial<UsageEntry> = {}): UsageEntry {
  return {
    at: 0,
    model: "m",
    ok: true,
    calls: 1,
    totalMs: 1000,
    inputTokens: 1000,
    cachedTokens: 500,
    costUsd: 0.0001,
    ...overrides,
  };
}

describe("summarize", () => {
  it("knows nothing about an empty tab", () => {
    expect(summarize([])).toEqual({
      checks: 0,
      calls: null,
      averageMs: null,
      cacheRate: null,
      costUsd: null,
      unknownCosts: 0,
    });
  });

  it("pools the cache rate over tokens, not over checks", () => {
    const s = summarize([
      entry({ inputTokens: 1000, cachedTokens: 900 }),
      entry({ inputTokens: 3000, cachedTokens: 0 }),
    ]);
    expect(s.cacheRate).toBeCloseTo(900 / 4000);
  });

  it("leaves out of the cache rate a check missing either token number", () => {
    const s = summarize([
      entry({ inputTokens: 1000, cachedTokens: 250 }),
      entry({ inputTokens: 5000, cachedTokens: null }),
      entry({ inputTokens: null, cachedTokens: 5000 }),
    ]);
    expect(s.cacheRate).toBeCloseTo(0.25);
  });

  it("has no cache rate when no input tokens are known", () => {
    expect(summarize([entry({ inputTokens: 0, cachedTokens: 0 })]).cacheRate).toBeNull();
  });

  it("averages the known times and sums the known calls and costs, counting the unknown costs", () => {
    const s = summarize([
      entry({ totalMs: 1000, calls: 1, costUsd: 0.0001 }),
      entry({ totalMs: 3000, calls: 2, costUsd: 0.0002 }),
      entry({ ok: false, totalMs: null, calls: null, inputTokens: null, cachedTokens: null, costUsd: null }),
    ]);
    expect(s.checks).toBe(3);
    expect(s.averageMs).toBe(2000);
    expect(s.calls).toBe(3);
    expect(s.costUsd).toBeCloseTo(0.0003);
    expect(s.unknownCosts).toBe(1);
  });

  it("has no cost total when every cost is unknown", () => {
    const s = summarize([entry({ costUsd: null }), entry({ costUsd: null })]);
    expect(s.costUsd).toBeNull();
    expect(s.unknownCosts).toBe(2);
  });

  it("counts a check that cost nothing as a known $0", () => {
    const s = summarize([entry({ calls: 0, costUsd: 0 })]);
    expect(s.costUsd).toBe(0);
    expect(s.calls).toBe(0);
    expect(s.unknownCosts).toBe(0);
  });
});
