import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import zh from "../i18n/zh.json";
import { format } from "../i18n/messages";
import { SOURCES, documentOut, page, result } from "../test/fixtures";
import { renderRoute, stubApi } from "../test/render";

const results = (n: number) =>
  Array.from({ length: n }, (_, i) => result({ id: `00000000-0000-0000-0000-0000000000${10 + i}` }));

const searchCalls = (calls: string[]) =>
  calls.filter((c) => c.startsWith("/api/search")).map((c) => c.slice("/api/search?".length));

describe("Results page", () => {
  it("sends the URL's query to the API and lists the results", async () => {
    const calls = stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page(results(2))] });
    renderRoute("/search?all=a&all=b&sort=oldest");
    await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(2));
    expect(searchCalls(calls)).toEqual(["all=a&all=b&sort=oldest"]);
    expect(screen.getByText(format(zh["results.count"], { n: 2 }))).toBeDefined();
    expect(screen.getByRole<HTMLInputElement>("searchbox").value).toBe("a b");
  });

  it("calls nothing for a link it cannot read, and offers it without the unreadable part", async () => {
    const calls = stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page([])] });
    renderRoute("/search?al=x&all=y");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("al");
    expect(within(alert).getByRole("link").getAttribute("href")).toBe("/search?all=y");
    expect(searchCalls(calls)).toEqual([]);
  });

  it("shows a year view: the year marked, its count and each source's share", async () => {
    stubApi({
      "/api/sources": [200, SOURCES],
      "/api/search": [200, page(results(1), { total: 22 })],
    });
    renderRoute("/search?from=2008&to=2008&sort=oldest");
    await screen.findByText(format(zh["results.yearCount"], { year: 2008, n: 22 }));
    const marked = await screen.findByRole("link", { current: "page" });
    expect(marked.getAttribute("href")).toBe("/search?from=2008&to=2008&sort=oldest");
    expect(screen.getByText(format(zh["results.sourceCount"], { name: "blog-zh", n: 20 }))).toBeDefined();
    expect(screen.getByText(format(zh["results.sourceCount"], { name: "mirror-zh", n: 2 }))).toBeDefined();
  });

  it("names only the sources that have posts in that year", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page(results(1), { total: 25 })] });
    renderRoute("/search?from=2007&to=2007&sort=oldest");
    await screen.findByText(format(zh["results.sourceCount"], { name: "blog-zh", n: 25 }));
    expect(screen.queryByText(/mirror-zh/)).toBeNull();
  });

  it("opens a result with the way back to these results", async () => {
    stubApi({
      "/api/sources": [200, SOURCES],
      "/api/search": [200, page(results(1))],
      "/api/documents/": [200, documentOut()],
    });
    renderRoute("/search?all=a&page=2");
    fireEvent.click(await screen.findByRole("link", { name: /plain/ }));
    const back = await screen.findByRole("link", { name: zh["doc.back"] });
    expect(back.getAttribute("href")).toBe("/search?all=a&page=2");
  });

  it("has no year strip outside a plain year view", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page(results(1))] });
    renderRoute("/search?all=a&from=2008&to=2008");
    await screen.findByText(format(zh["results.count"], { n: 1 }));
    expect(screen.queryByRole("link", { current: "page" })).toBeNull();
  });

  it("pages through the URL, keeping the query", async () => {
    stubApi({
      "/api/sources": [200, SOURCES],
      "/api/search": [200, page(results(20), { total: 45, page: 2 })],
    });
    renderRoute("/search?all=a&page=2");
    const pager = await screen.findByRole("navigation", { name: zh["pager.label"] });
    expect(within(pager).getByText(format(zh["pager.page"], { page: 2, pages: 3 }))).toBeDefined();
    expect(within(pager).getByRole("link", { name: zh["pager.prev"] }).getAttribute("href")).toBe("/search?all=a");
    expect(within(pager).getByRole("link", { name: zh["pager.next"] }).getAttribute("href")).toBe(
      "/search?all=a&page=3",
    );
  });

  it("shows no pager for a single page", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page(results(20), { total: 20 })] });
    renderRoute("/search?all=a");
    await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(20));
    expect(screen.queryByRole("navigation", { name: zh["pager.label"] })).toBeNull();
  });

  it("says when a page is past the end and links the last one", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page([], { total: 45, page: 9 })] });
    renderRoute("/search?all=a&page=9");
    await screen.findByText(zh["results.pastEnd"]);
    expect(screen.getByRole("link", { name: zh["results.lastPage"] }).getAttribute("href")).toBe(
      "/search?all=a&page=3",
    );
  });

  it("says so when nothing matches", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page([])] });
    renderRoute("/search?all=zzz");
    await screen.findByText(zh["results.empty.title"]);
  });

  it("switches order on the same query, from page 1", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page(results(1))] });
    renderRoute("/search?all=a&page=2");
    const order = await screen.findByRole("navigation", { name: zh["results.sort"] });
    expect(within(order).getByRole("link", { name: zh["results.sort.oldest"] }).getAttribute("href")).toBe(
      "/search?all=a&sort=oldest",
    );
    expect(within(order).getByRole("link", { name: zh["results.sort.newest"] }).getAttribute("aria-current")).toBe(
      "true",
    );
  });

  it("searches from the bar with the other conditions kept and the page reset", async () => {
    const { router } = (stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page([])] }),
    renderRoute("/search?all=a&regex=x&page=3"));
    const box = await screen.findByRole("searchbox");
    fireEvent.change(box, { target: { value: "c\u3000d" } });
    fireEvent.submit(box.closest("form")!);
    await waitFor(() => expect(router.state.location.search).toBe("?all=c&all=d&regex=x"));
  });
});

describe("Results ranked by relevance (DESIGN 10.1 step 3)", () => {
  it("sends q as typed, shows it in the bar and counts a ranking, not matches", async () => {
    const calls = stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page(results(2), { total: 50 })] });
    renderRoute("/search?q=a%20%20b&sort=semantic");
    await screen.findByText(format(zh["results.rankedCount"], { n: 50 }));
    expect(screen.queryByText(format(zh["results.count"], { n: 50 }))).toBeNull();
    expect(searchCalls(calls)).toEqual(["q=a++b&sort=semantic"]);
    expect(screen.getByRole<HTMLInputElement>("searchbox").value).toBe("a  b");
  });

  it("offers the three orders, each moving the text between q and all", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page(results(1))] });
    renderRoute("/search?q=a+b&sort=semantic&page=2");
    const order = await screen.findByRole("navigation", { name: zh["results.sort"] });
    const href = (key: "results.sort.semantic" | "results.sort.oldest" | "results.sort.newest") =>
      within(order).getByRole("link", { name: zh[key] }).getAttribute("href");
    expect(within(order).getAllByRole("link").map((l) => l.textContent)).toEqual([
      zh["results.sort.semantic"],
      zh["results.sort.oldest"],
      zh["results.sort.newest"],
    ]);
    expect(href("results.sort.semantic")).toBe("/search?q=a+b&sort=semantic");
    expect(href("results.sort.newest")).toBe("/search?all=a&all=b");
    expect(href("results.sort.oldest")).toBe("/search?all=a&all=b&sort=oldest");
  });

  it("offers the ranking from date order only when it drops nothing", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page(results(1))] });
    const first = renderRoute("/search?all=a&all=b");
    const order = await screen.findByRole("navigation", { name: zh["results.sort"] });
    expect(within(order).getByRole("link", { name: zh["results.sort.semantic"] }).getAttribute("href")).toBe(
      "/search?q=a+b&sort=semantic",
    );
    first.unmount();
    for (const url of ["/search?all=a&not=b", "/search?from=2008&to=2008&sort=oldest"]) {
      const view = renderRoute(url);
      const nav = await screen.findByRole("navigation", { name: zh["results.sort"] });
      expect(within(nav).queryByRole("link", { name: zh["results.sort.semantic"] }), url).toBeNull();
      view.unmount();
    }
  });

  it("keeps the ranking when the bar is searched again", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page([])] });
    const { router } = renderRoute("/search?q=a&sort=semantic&from=2008&page=2");
    const box = await screen.findByRole("searchbox");
    fireEvent.change(box, { target: { value: " c d " } });
    fireEvent.submit(box.closest("form")!);
    await waitFor(() => expect(router.state.location.search).toBe("?q=c+d&from=2008&sort=semantic"));
  });

  it("shows an error on q under the search bar", async () => {
    stubApi({
      "/api/sources": [200, SOURCES],
      "/api/search": [422, { detail: [{ loc: ["query", "q"], type: "string_too_long", msg: "too long" }] }],
    });
    renderRoute("/search?q=x&sort=semantic");
    await waitFor(() => expect(screen.getByRole("searchbox").getAttribute("aria-invalid")).toBe("true"));
    expect(document.getElementById("search-error")?.textContent).toContain("too long");
  });

  it("says when the ranking is off, with the same search newest first, no retry", async () => {
    stubApi({
      "/api/sources": [200, SOURCES],
      "/api/search": [503, { detail: "d", type: "semantic_unavailable" }],
    });
    renderRoute("/search?q=a+b&sort=semantic&from=2008");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(zh["error.semanticOff.title"]);
    expect(within(alert).queryByRole("button", { name: zh["error.retry"] })).toBeNull();
    expect(screen.getByRole("link", { name: zh["error.semanticOff.newest"] }).getAttribute("href")).toBe(
      "/search?all=a&all=b&from=2008",
    );
  });
});

describe("Results errors", () => {
  const bad = (loc: string[], type: string, msg: string) => [422, { detail: [{ loc, type, msg }] }] as [number, unknown];

  it("shows a bad regex in zh with Postgres's message small, and Edit opens the sheet with it", async () => {
    stubApi({
      "/api/sources": [200, SOURCES],
      "/api/search": bad(["query", "regex"], "bad_regex", "invalid regular expression: parentheses () not balanced"),
    });
    renderRoute("/search?regex=(a");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(zh["error.badRegex"]);
    expect(alert.textContent).toContain("parentheses () not balanced");
    fireEvent.click(within(alert).getByRole("button", { name: zh["error.edit"] }));
    const sheet = screen.getByRole("dialog");
    const field = within(sheet).getByRole("textbox", { name: new RegExp(zh["sheet.regex"]) });
    expect(field.getAttribute("aria-invalid")).toBe("true");
    expect(sheet.textContent).toContain(zh["error.badRegex"]);
    expect(screen.getByRole("searchbox").getAttribute("aria-invalid")).toBeNull();
  });

  it("shows an error on `all` under the search bar, not as a page line", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": bad(["query", "all", "0"], "value_error", "term is empty") });
    renderRoute("/search?all=x");
    await waitFor(() => expect(screen.getByRole("searchbox").getAttribute("aria-invalid")).toBe("true"));
    const message = document.getElementById("search-error");
    expect(message?.textContent).toContain(zh["error.badField"]);
    expect(message?.textContent).toContain("term is empty");
    expect(screen.queryByRole("button", { name: zh["error.edit"] })).toBeNull();
  });

  const cases: [string, [number, unknown], string, boolean][] = [
    ["database", [503, { detail: "d", type: "database_unavailable" }], zh["error.database.title"], true],
    ["timeout", [503, { detail: "d", type: "search_timeout" }], zh["error.timeout.title"], false],
    ["rate limited", [429, { detail: "d", type: "rate_limited" }], zh["error.rateLimited.title"], true],
    ["unknown 500", [500, null], zh["error.unknown.title"], true],
  ];
  for (const [name, answer, title, retry] of cases) {
    it(`shows the ${name} state${retry ? " with a retry" : " without a retry"}`, async () => {
      stubApi({ "/api/sources": [200, SOURCES], "/api/search": answer });
      renderRoute("/search?all=a");
      const alert = await screen.findByRole("alert");
      expect(alert.textContent).toContain(title);
      expect(within(alert).queryByRole("button", { name: zh["error.retry"] }) !== null).toBe(retry);
    });
  }

  it("retries the same query", async () => {
    let n = 0;
    const calls = stubApi({
      "/api/sources": [200, SOURCES],
      "/api/search": () => {
        n += 1;
        return Promise.resolve(
          n === 1
            ? new Response(JSON.stringify({ detail: "d", type: "database_unavailable" }), { status: 503 })
            : new Response(JSON.stringify(page(results(1))), { status: 200 }),
        );
      },
    });
    renderRoute("/search?all=a");
    fireEvent.click(await screen.findByRole("button", { name: zh["error.retry"] }));
    await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(1));
    expect(searchCalls(calls)).toEqual(["all=a", "all=a"]);
  });

  it("tells offline from an unreachable server", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": () => Promise.reject(new TypeError("Failed to fetch")) });
    const onLine = Object.getOwnPropertyDescriptor(Navigator.prototype, "onLine")!;
    Object.defineProperty(Navigator.prototype, "onLine", { configurable: true, get: () => false });
    try {
      renderRoute("/search?all=a");
      const text = (await screen.findByRole("alert")).textContent;
      expect(text).toContain(zh["error.offline.title"]);
      expect(text).toContain(zh["error.offline.body"]); // API mode: only search needs the network
    } finally {
      Object.defineProperty(Navigator.prototype, "onLine", onLine);
    }
  });

  it("calls an unanswered request unreachable when online", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": () => Promise.reject(new TypeError("Failed to fetch")) });
    renderRoute("/search?all=a");
    expect((await screen.findByRole("alert")).textContent).toContain(zh["error.unreachable.title"]);
  });
});
