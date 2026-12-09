import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { SourceOut } from "../api/client";
import zh from "../i18n/zh.json";
import { PACK } from "../pack";
import { renderApp } from "../test/render";
import { About, CONTACT_EMAIL, CONTACT_URL, oldestFirst } from "./About";

const SOURCES: SourceOut[] = [
  {
    source_key: "lina_blog",
    name: { zh: "blog-zh", en: "blog-en" },
    platform: "sina_blog",
    role: "idol",
    documents: 51,
    first: "2007-03-16",
    last: null,
    years: [{ year: 2007, documents: 51 }],
  },
];

function stubSources(body: unknown, status = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(JSON.stringify(body), { status }))),
  );
}

describe("About", () => {
  it("shows every profile fact once, each with its source tag", () => {
    stubSources([]);
    const { container } = renderApp(<About pack={PACK} />);
    const rows = [...container.querySelectorAll("dl > div")];
    expect(rows.map((r) => r.querySelector("dt")?.textContent)).toEqual(
      PACK.profile.facts.map((f) => (f.emoji ?? "") + f.label.zh),
    );
    rows.forEach((row, i) => {
      const fact = PACK.profile.facts[i]!;
      const source = PACK.profile.sources.find((s) => s.id === fact.source)!;
      const tag = [...row.querySelectorAll("a")].find((a) => a.textContent === source.tag.zh);
      expect(tag?.getAttribute("href"), fact.key).toBe(source.url);
    });
  });

  it("links a reference exactly where the pack has one", () => {
    stubSources([]);
    renderApp(<About pack={PACK} />);
    // by text, not by role: an <a> without href is no link and would be missed
    const refs = screen.getAllByText(zh["about.profile.ref"]);
    expect(refs.map((a) => a.getAttribute("href"))).toEqual(
      PACK.profile.facts.filter((f) => f.ref !== null).map((f) => f.ref),
    );
  });

  it("lists the archive's sources with tappable years and a dash for an unknown date", async () => {
    stubSources(SOURCES);
    renderApp(<About pack={PACK} />);
    await waitFor(() => expect(screen.getByRole("heading", { name: "blog-zh" })).toBeDefined());
    const year = screen.getByRole("link", { name: zh["strip.year"].replace("{year}", "2007").replace("{n}", "51") });
    expect(year.getAttribute("href")).toBe("/search?from=2007&to=2007&sort=oldest");
    expect(screen.getByText(/2007-03-16/).textContent).toContain(String.fromCharCode(0x2014));
  });

  it("says the archive cannot be reached when the call fails", async () => {
    stubSources({ detail: "down", type: "database_unavailable" }, 503);
    renderApp(<About pack={PACK} />);
    await waitFor(() => expect(screen.getByText(zh["strip.error"])).toBeDefined());
  });

  it("gives both contacts: GitHub issues and Yuhan's email (her decision, DESIGN 9.2)", () => {
    stubSources([]);
    renderApp(<About pack={PACK} />);
    const issues = screen.getByRole("link", { name: CONTACT_URL.replace("https://", "") });
    expect(issues.getAttribute("href")).toBe("https://github.com/byhAnita/fanchive/issues");
    const mail = screen.getByRole("link", { name: CONTACT_EMAIL });
    expect(mail.getAttribute("href")).toBe("mailto:anitayh1119@gmail.com");
  });
});

describe("oldestFirst", () => {
  it("puts the earliest source first and a source with no date last", () => {
    const mk = (key: string, first: string | null) => ({ ...SOURCES[0]!, source_key: key, first });
    const order = oldestFirst([mk("mirror", "2018-12-07"), mk("none", null), mk("blog", "2007-03-16")]);
    expect(order.map((s) => s.source_key)).toEqual(["blog", "mirror", "none"]);
  });
});
