import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { SourceOut } from "../api/client";
import zh from "../i18n/zh.json";
import { renderApp } from "../test/render";
import { YearStrip } from "./YearStrip";

const SOURCES: SourceOut[] = [
  {
    source_key: "blog",
    name: { zh: "blog" },
    platform: "sina_blog",
    role: "idol",
    documents: 51,
    first: "2007-03-16",
    last: "2010-03-08",
    years: [
      { year: 2007, documents: 30 },
      { year: 2010, documents: 1 },
    ],
  },
  {
    source_key: "mirror",
    name: { zh: "mirror" },
    platform: "weibo",
    role: "idol",
    documents: 9,
    first: "2018-12-07",
    last: "2019-01-01",
    years: [
      { year: 2010, documents: 2 },
      { year: 2018, documents: 9 },
    ],
  },
];

describe("YearStrip", () => {
  it("links each year with posts to that year's results, oldest first", () => {
    renderApp(<YearStrip sources={{ status: "ok", data: SOURCES }} />);
    const links = screen.getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual([
      "/search?from=2007&to=2007&sort=oldest",
      "/search?from=2010&to=2010&sort=oldest",
      "/search?from=2018&to=2018&sort=oldest",
    ]);
    // the count is summed over both sources
    expect(links[1]!.getAttribute("aria-label")).toBe(
      zh["strip.year"].replace("{year}", "2010").replace("{n}", "3"),
    );
  });

  it("shows the empty years as breaks, not as links", () => {
    renderApp(<YearStrip sources={{ status: "ok", data: SOURCES }} />);
    const gaps = screen.getAllByRole("listitem").filter((li) => li.querySelector("a") === null);
    expect(gaps.map((li) => li.textContent)).toEqual([
      zh["strip.gap"].replace("{from}", "2008").replace("{to}", "2009"),
      zh["strip.gap"].replace("{from}", "2011").replace("{to}", "2017"),
    ]);
  });

  it("shows the loading line", () => {
    renderApp(<YearStrip sources={{ status: "loading" }} />);
    expect(screen.getByText(zh["strip.loading"])).toBeDefined();
  });

  it("shows the error line", () => {
    renderApp(<YearStrip sources={{ status: "error", error: new Error("x") }} />);
    expect(screen.getByText(zh["strip.error"])).toBeDefined();
  });

  it("shows the empty line when no source has posts", () => {
    renderApp(<YearStrip sources={{ status: "ok", data: [] }} />);
    expect(screen.getByText(zh["strip.empty"])).toBeDefined();
  });
});
