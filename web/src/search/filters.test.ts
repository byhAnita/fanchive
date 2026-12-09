import { describe, expect, it } from "vitest";
import type { SourceOut } from "../api/client";
import { filterChoices, safeHref, sourceName } from "./filters";

function source(key: string, platform: string, role: SourceOut["role"], years: [number, number][]): SourceOut {
  return {
    source_key: key,
    name: { zh: `${key}-zh`, en: `${key}-en` },
    platform,
    role,
    documents: years.reduce((n, [, d]) => n + d, 0),
    first: null,
    last: null,
    years: years.map(([year, documents]) => ({ year, documents })),
  };
}

const DEMO = [
  source("blog", "sina_blog", "idol", [[2007, 25], [2008, 20]]),
  source("mirror", "weibo", "idol", [[2018, 1], [2026, 30]]),
];

describe("filterChoices", () => {
  it("shows the source filter and hides platform (one source each) and role (one value) in the demo", () => {
    const c = filterChoices(DEMO);
    expect(c.source).toEqual([
      { value: "blog", documents: 45 },
      { value: "mirror", documents: 31 },
    ]);
    expect(c.platform).toEqual([]);
    expect(c.role).toEqual([]);
  });

  it("shows platform and role once they split the sources differently", () => {
    const c = filterChoices([...DEMO, source("fans", "weibo", "fan", [[2019, 5]])]);
    expect(c.platform.map((x) => x.value).sort()).toEqual(["sina_blog", "weibo"]);
    expect(c.platform.find((x) => x.value === "weibo")?.documents).toBe(36);
    expect(c.role.map((x) => x.value).sort()).toEqual(["fan", "idol"]);
  });

  it("lists the oldest source first, whatever the API's order", () => {
    const reversed = [
      { ...DEMO[1]!, first: "2018-12-07" },
      { ...DEMO[0]!, first: "2007-03-16" },
    ];
    expect(filterChoices(reversed).source.map((c) => c.value)).toEqual(["blog", "mirror"]);
  });

  it("hides the source filter for a single source", () => {
    expect(filterChoices([DEMO[0]!]).source).toEqual([]);
  });

  it("offers the years that have documents, oldest first", () => {
    const withEmpty = [...DEMO, source("x", "weibo", "fan", [[2012, 0]])];
    expect(filterChoices(withEmpty).years).toEqual([2007, 2008, 2018, 2026]);
  });
});

describe("sourceName", () => {
  it("uses the UI language, then zh, then the key", () => {
    expect(sourceName(DEMO, "blog", "en")).toBe("blog-en");
    expect(sourceName(DEMO, "blog", "fr")).toBe("blog-zh");
    expect(sourceName(DEMO, "gone", "zh")).toBe("gone");
    expect(sourceName(null, "blog", "zh")).toBe("blog");
  });
});

describe("safeHref", () => {
  it("keeps http and https links", () => {
    expect(safeHref("https://weibo.com/x")).toBe("https://weibo.com/x");
    expect(safeHref("http://blog.sina.com.cn/s/1.html")).toBe("http://blog.sina.com.cn/s/1.html");
  });

  it("draws no link for any other scheme or for garbage", () => {
    for (const url of ["javascript:alert(1)", " JavaScript:alert(1)", "data:text/html,x", "ftp://x/y", "/d/1", "", null, undefined]) {
      expect(safeHref(url), String(url)).toBeNull();
    }
  });
});
