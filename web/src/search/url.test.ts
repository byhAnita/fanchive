import { describe, expect, it } from "vitest";
import { FROM_START_HREF, yearHref } from "../home/strip";
import {
  EMPTY_QUERY,
  boxQuery,
  parseSearch,
  plainYear,
  searchHref,
  searchParams,
  sheetActive,
  splitTerms,
} from "./url";
import type { SearchQuery } from "./url";

const parse = (qs: string) => parseSearch(new URLSearchParams(qs));

describe("splitTerms", () => {
  it("splits on ASCII and ideographic spaces and drops empty pieces", () => {
    expect(splitTerms("  a\u3000b\tc  d ")).toEqual(["a", "b", "c", "d"]);
    expect(splitTerms(" \u3000 ")).toEqual([]);
  });
});

describe("URL and query", () => {
  const QUERIES: SearchQuery[] = [
    EMPTY_QUERY,
    { ...EMPTY_QUERY, all: ["a", "b"], page: 3 },
    { ...EMPTY_QUERY, any: ["x"], not: ["y", "z"], regex: "a|b", sort: "oldest" },
    { ...EMPTY_QUERY, from: 2007, to: 2009, source: ["s1", "s2"] },
    { ...EMPTY_QUERY, platform: ["weibo"], role: ["idol"], lang: ["zh"] },
    { ...EMPTY_QUERY, all: ["100%", "a&b=c"], regex: "^\\d+ $" },
  ];

  it("reads back every query it writes", () => {
    for (const query of QUERIES) {
      const { query: back, problems } = parse(searchParams(query).toString());
      expect(problems).toEqual([]);
      expect(back).toEqual(query);
    }
  });

  it("leaves the defaults out of the URL", () => {
    expect(searchHref(EMPTY_QUERY)).toBe("/search");
    expect(searchHref({ ...EMPTY_QUERY, sort: "oldest", page: 2 })).toBe("/search?sort=oldest&page=2");
  });

  it("names an unknown key instead of dropping it", () => {
    const { problems } = parse("al=x&all=y");
    expect(problems).toEqual(["al"]);
  });

  it("names a value it cannot read", () => {
    expect(parse("page=abc").problems).toEqual(["page"]);
    expect(parse("page=0").problems).toEqual(["page"]);
    expect(parse("sort=random").problems).toEqual(["sort"]);
    expect(parse("from=20x8").problems).toEqual(["from"]);
    expect(parse("to=").problems).toEqual(["to"]);
    expect(parse("regex=a&regex=b").problems).toEqual(["regex"]);
  });

  it("reads a good URL without problems", () => {
    const { query, problems } = parse("all=a&from=2008&to=2008&sort=oldest&page=2");
    expect(problems).toEqual([]);
    expect(query).toEqual({ ...EMPTY_QUERY, all: ["a"], from: 2008, to: 2008, sort: "oldest", page: 2 });
  });
});

describe("links the app makes", () => {
  it("year links and the read-from-the-start link go oldest first", () => {
    expect(parse(new URL(yearHref(2007), "http://x").search).query).toEqual({
      ...EMPTY_QUERY,
      from: 2007,
      to: 2007,
      sort: "oldest",
    });
    expect(FROM_START_HREF).toBe("/search?sort=oldest");
  });

  it("the home box: terms newest first, an empty box everything oldest first", () => {
    expect(boxQuery(" a\u3000b ")).toEqual({ ...EMPTY_QUERY, all: ["a", "b"] });
    expect(searchHref(boxQuery("  "))).toBe(FROM_START_HREF);
  });
});

describe("plainYear and sheetActive", () => {
  it("is a year only when from = to and nothing else narrows", () => {
    expect(plainYear({ ...EMPTY_QUERY, from: 2008, to: 2008, sort: "oldest", page: 2 })).toBe(2008);
    expect(plainYear({ ...EMPTY_QUERY, from: 2008, to: 2009 })).toBeNull();
    expect(plainYear({ ...EMPTY_QUERY, from: 2008, to: null })).toBeNull();
    expect(plainYear({ ...EMPTY_QUERY, from: 2008, to: 2008, all: ["a"] })).toBeNull();
    expect(plainYear({ ...EMPTY_QUERY, from: 2008, to: 2008, source: ["s"] })).toBeNull();
    expect(plainYear({ ...EMPTY_QUERY, from: 2008, to: 2008, regex: "a" })).toBeNull();
  });

  it("marks the filter button for each sheet field, not for the search box or sort", () => {
    expect(sheetActive({ ...EMPTY_QUERY, all: ["a"], sort: "oldest", page: 4 })).toBe(false);
    const fields: Partial<SearchQuery>[] = [
      { any: ["a"] },
      { not: ["a"] },
      { regex: "a" },
      { from: 2008 },
      { to: 2008 },
      { platform: ["p"] },
      { source: ["s"] },
      { role: ["r"] },
      { lang: ["l"] },
    ];
    for (const field of fields) {
      expect(sheetActive({ ...EMPTY_QUERY, ...field }), JSON.stringify(field)).toBe(true);
    }
  });
});
