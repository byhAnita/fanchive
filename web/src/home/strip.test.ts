import { describe, expect, it } from "vitest";
import type { SourceOut } from "../api/client";
import { FROM_START_HREF, buildStrip, perYear, yearHref } from "./strip";

function source(key: string, years: [number, number][]): SourceOut {
  return {
    source_key: key,
    name: { zh: key },
    platform: "weibo",
    role: "idol",
    documents: years.reduce((n, [, d]) => n + d, 0),
    first: null,
    last: null,
    years: years.map(([year, documents]) => ({ year, documents })),
  };
}

describe("perYear", () => {
  it("sums each year over every source", () => {
    const counts = perYear([
      source("blog", [
        [2007, 20],
        [2008, 5],
      ]),
      source("mirror", [
        [2008, 3],
        [2019, 40],
      ]),
    ]);
    expect([...counts.entries()].sort()).toEqual([
      [2007, 20],
      [2008, 8],
      [2019, 40],
    ]);
  });
});

describe("buildStrip", () => {
  it("is empty when nothing has posts", () => {
    expect(buildStrip(new Map())).toEqual([]);
    expect(buildStrip(new Map([[2010, 0]]))).toEqual([]);
  });

  it("merges a run of empty years into one gap (the demo's 2011-2017)", () => {
    const counts = new Map([
      [2009, 4],
      [2010, 2],
      [2018, 1],
      [2019, 40],
    ]);
    expect(buildStrip(counts)).toEqual([
      { kind: "year", year: 2009, count: 4 },
      { kind: "year", year: 2010, count: 2 },
      { kind: "gap", from: 2011, to: 2017 },
      { kind: "year", year: 2018, count: 1 },
      { kind: "year", year: 2019, count: 40 },
    ]);
  });

  it("makes a single empty year its own gap, and a zero count counts as empty", () => {
    const counts = new Map([
      [2007, 3],
      [2008, 0],
      [2010, 1],
    ]);
    expect(buildStrip(counts)).toEqual([
      { kind: "year", year: 2007, count: 3 },
      { kind: "gap", from: 2008, to: 2009 },
      { kind: "year", year: 2010, count: 1 },
    ]);
    expect(buildStrip(new Map([[2007, 1], [2009, 1]]))).toEqual([
      { kind: "year", year: 2007, count: 1 },
      { kind: "gap", from: 2008, to: 2008 },
      { kind: "year", year: 2009, count: 1 },
    ]);
  });

  it("starts at the first year with posts and ends at the last, whatever the map order", () => {
    const items = buildStrip(
      new Map([
        [2019, 1],
        [2005, 0],
        [2007, 2],
        [2030, 0],
      ]),
    );
    expect(items[0]).toEqual({ kind: "year", year: 2007, count: 2 });
    expect(items[items.length - 1]).toEqual({ kind: "year", year: 2019, count: 1 });
  });
});

describe("links", () => {
  it("opens one year, oldest first, with the API's own parameter names", () => {
    const url = new URL(yearHref(2007), "https://example.org");
    expect(url.pathname).toBe("/search");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      from: "2007",
      to: "2007",
      sort: "oldest",
    });
  });

  it("reads from the start: no terms, oldest first", () => {
    const url = new URL(FROM_START_HREF, "https://example.org");
    expect(url.pathname).toBe("/search");
    expect(Object.fromEntries(url.searchParams)).toEqual({ sort: "oldest" });
  });
});
