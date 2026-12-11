import { describe, expect, it } from "vitest";
import { FROM_START_HREF, yearHref } from "../home/strip";
import {
  EMPTY_QUERY,
  boxQuery,
  canRank,
  fieldText,
  parseSearch,
  plainYear,
  searchHref,
  searchParams,
  sheetActive,
  splitTerms,
  withSort,
  withText,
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
    { ...EMPTY_QUERY, q: "  a\u3000b & c=d ", sort: "semantic", from: 2008, page: 2 },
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
    expect(parse("q=a&q=b").problems).toEqual(["q"]);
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

  it("the home box: the text ranked by relevance, an empty box everything oldest first", () => {
    expect(boxQuery(" a\u3000b ")).toEqual({ ...EMPTY_QUERY, q: "a\u3000b", sort: "semantic" });
    expect(searchHref(boxQuery(" a b "))).toBe("/search?q=a+b&sort=semantic");
    expect(searchHref(boxQuery("  "))).toBe(FROM_START_HREF);
  });
});

describe("text and order", () => {
  const ranked: SearchQuery = { ...EMPTY_QUERY, q: "a  b", sort: "semantic", from: 2008, page: 3 };
  const dated: SearchQuery = { ...EMPTY_QUERY, all: ["a", "b"], sort: "oldest", from: 2008, page: 3 };

  it("the search field: q as typed when ranked, all terms in date order, page back to 1", () => {
    expect(withText(ranked, " x\u3000y ")).toEqual({ ...ranked, q: "x\u3000y", page: 1 });
    expect(withText(dated, " x\u3000y ")).toEqual({ ...dated, all: ["x", "y"], page: 1 });
    expect(withText(ranked, "  ")).toEqual({ ...ranked, q: null, sort: "oldest", page: 1 });
    expect(fieldText(ranked)).toBe("a  b");
    expect(fieldText(dated)).toBe("a b");
  });

  it("moves the text between q and all when the order changes", () => {
    expect(withSort(ranked, "newest")).toEqual({ ...ranked, q: null, all: ["a", "b"], sort: "newest", page: 1 });
    expect(withSort(dated, "semantic")).toEqual({ ...dated, all: [], q: "a b", sort: "semantic", page: 1 });
    expect(withSort(dated, "newest")).toEqual({ ...dated, sort: "newest", page: 1 });
    expect(withSort(ranked, "semantic")).toEqual({ ...ranked, page: 1 });
  });

  it("offers the ranking only when it drops nothing", () => {
    expect(canRank(ranked)).toBe(true);
    expect(canRank(dated)).toBe(true);
    expect(canRank({ ...dated, all: [] })).toBe(false);
    expect(canRank({ ...dated, any: ["x"] })).toBe(false);
    expect(canRank({ ...dated, not: ["x"] })).toBe(false);
    expect(canRank({ ...dated, regex: "x" })).toBe(false);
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
    expect(plainYear({ ...EMPTY_QUERY, from: 2008, to: 2008, q: "a", sort: "semantic" })).toBeNull();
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
