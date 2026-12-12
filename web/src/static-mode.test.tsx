// The app in static mode (DESIGN 11.2): every answer comes from archive.json
// under the base path, the search field is gone, filters stay, and a link with
// search words gets the "search comes later" notice instead of results.
import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import fixture from "./api/fixtures/archive.json";
import { describeError, canRetry } from "./api/errors";
import { SearchUnavailable } from "./api/failures";
import { forgetArchive } from "./api/static";
import zh from "./i18n/zh.json";
import { format } from "./i18n/messages";
import { renderRoute, stubApi } from "./test/render";

vi.mock("./api/mode", () => ({ IS_STATIC: true, STATIC_DATA: "archive.json" }));

function serveArchive() {
  forgetArchive();
  return stubApi({ "/archive.json": [200, fixture] });
}

describe("static mode", () => {
  it("draws the home page from the archive, with no search field", async () => {
    const calls = serveArchive();
    renderRoute("/");
    await screen.findByRole("link", { name: /2009/ });
    expect(screen.queryByRole("searchbox")).toBeNull();
    expect(calls.every((c) => c === "/archive.json")).toBe(true);
    expect(calls.length).toBeGreaterThan(0);
  });

  it("lists a year from the archive, with the filters button and no search field", async () => {
    const calls = serveArchive();
    renderRoute("/search?from=2009&to=2009&sort=oldest");
    await screen.findByText(format(zh["results.yearCount"], { year: 2009, n: 4 }));
    expect(screen.getAllByRole("listitem").length).toBeGreaterThanOrEqual(4);
    expect(screen.queryByRole("searchbox")).toBeNull();
    expect(screen.getByRole("button", { name: zh["search.filtersOn"] })).toBeDefined(); // a year is set
    expect(calls.some((c) => c.startsWith("/api/"))).toBe(false);
  });

  it("answers a link with search words with the notice and a way to the same years", async () => {
    serveArchive();
    renderRoute("/search?all=x&from=2009&to=2009&sort=oldest");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(zh["error.searchLater.body"]);
    expect(within(alert).queryByRole("button")).toBeNull(); // retrying cannot help
    const browse = screen.getByRole("link", { name: zh["error.searchLater.browse"] });
    expect(browse.getAttribute("href")).toBe("/search?from=2009&to=2009&sort=oldest");
  });

  it("opens a post from the archive", async () => {
    serveArchive();
    const doc = fixture.documents[1]!;
    renderRoute(`/d/${doc.id}`);
    await waitFor(() => expect(document.body.textContent).toContain(doc.text.trim().slice(0, 4)));
  });

  it("filter sheet has no word or pattern fields", async () => {
    serveArchive();
    renderRoute("/search?sort=oldest");
    (await screen.findByRole("button", { name: zh["search.filters"] })).click();
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryAllByRole("textbox")).toEqual([]); // any, not, regex in API mode
    expect(screen.getByText(zh["sheet.years"])).toBeDefined();
  });

  it("says offline that reading needs the network too, not only search", async () => {
    forgetArchive();
    stubApi({ "/archive.json": () => Promise.reject(new TypeError("Failed to fetch")) });
    const onLine = Object.getOwnPropertyDescriptor(Navigator.prototype, "onLine")!;
    Object.defineProperty(Navigator.prototype, "onLine", { configurable: true, get: () => false });
    try {
      renderRoute(`/d/${fixture.documents[0]!.id}`);
      const text = (await screen.findByRole("alert")).textContent;
      expect(text).toContain(zh["error.offline.title"]);
      expect(text).toContain(zh["error.offline.bodyStatic"]);
    } finally {
      Object.defineProperty(Navigator.prototype, "onLine", onLine);
    }
  });

  it("has no fact-check: no Home card, no About section, a notice on /check", async () => {
    const calls = serveArchive();
    const home = renderRoute("/");
    await screen.findByRole("link", { name: /2009/ });
    expect(screen.queryByRole("link", { name: new RegExp(zh["home.check"]) })).toBeNull();
    home.unmount();
    const page = renderRoute("/check");
    await screen.findByText(zh["check.static"]);
    expect(screen.queryByLabelText(zh["check.claim.label"])).toBeNull();
    page.unmount();
    renderRoute("/about");
    await screen.findByRole("heading", { name: zh["about.privacy.title"] });
    expect(screen.queryByRole("heading", { name: zh["about.check.title"] })).toBeNull();
    expect(calls.some((c) => c.includes("/api/"))).toBe(false);
  });

  it("says on About that this version browses only", async () => {
    serveArchive();
    renderRoute("/about");
    expect(await screen.findByText(zh["error.searchLater.body"])).toBeDefined();
  });
});

describe("SearchUnavailable", () => {
  it("is its own problem, and not one a retry fixes", () => {
    const problem = describeError(new SearchUnavailable("x"), true);
    expect(problem).toEqual({ kind: "search_unavailable" });
    expect(canRetry(problem)).toBe(false);
  });
});
