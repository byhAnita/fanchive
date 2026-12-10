// Static mode's answers (DESIGN 11.2), on a fixture written by the real export
// (scripts/fixtures/make_static_archive.py): 7 posts, two sources, a post on each
// side of a Shanghai new year that falls on a different UTC day, a tie in time.
import { afterEach, describe, expect, it, vi } from "vitest";
import fixture from "./fixtures/archive.json";
import { ApiError, NetworkError, SearchUnavailable } from "./failures";
import { archiveDocument, archiveSearch, forgetArchive, loadArchive } from "./static";
import type { Archive } from "./static";

const archive = fixture as Archive;
/** The posts' external ids, which the fixture script put at the end of each url. */
const ext = (rows: { url: string }[]) => rows.map((r) => r.url.split("/").pop());
const search = (query: string) => archiveSearch(archive, new URLSearchParams(query));

describe("archiveSearch", () => {
  it("lists everything newest first by default, 20 to a page, as the API does", () => {
    const page = search("");
    expect(page).toMatchObject({ total: 7, page: 1, page_size: 20 });
    expect(ext(page.results)).toEqual(["f", "e", ...ext(archive.rows).slice(0, 5).reverse()]);
  });

  it("keeps the export's oldest order and sends rows without the archive's year", () => {
    const page = search("sort=oldest");
    expect(ext(page.results)).toEqual(ext(archive.rows));
    expect(ext(page.results).slice(0, 3)).toEqual(["g", "a", "b"]);
    expect(page.results.every((r) => !("year" in r))).toBe(true);
    const { year, ...first } = archive.rows[0]!;
    expect(year).toBe(2007);
    expect(page.results[0]).toEqual(first);
  });

  it("counts years in Asia/Shanghai, by the year the export wrote", () => {
    // a: 2008-12-31 23:59:59 there; b: 2009-01-01 00:00 there, still 2008 in UTC
    expect(ext(search("from=2008&to=2008&sort=oldest").results)).toEqual(["a"]);
    expect(ext(search("from=2009&to=2009&sort=oldest").results).sort()).toEqual(["b", "c", "d", "e"]);
    expect(search("from=2009").total).toBe(5);
    expect(search("to=2008").total).toBe(2);
  });

  it("filters by source, platform, role and language with any of the given values", () => {
    expect(ext(search("source=mirror:1&sort=oldest").results)).toEqual(["b", "d", "f"]);
    expect(search("source=mirror:1&source=blog:1").total).toBe(7);
    expect(ext(search("platform=sina_blog&sort=oldest").results)).toEqual(["g", "a", "c", "e"]);
    expect(ext(search("lang=en").results)).toEqual(["e"]);
    expect(search("role=idol").total).toBe(7);
    expect(search("role=fan").total).toBe(0);
  });

  it("slices pages and answers past the end with the total and no rows", () => {
    expect(ext(search("sort=oldest&page_size=2&page=2").results)).toEqual(ext(archive.rows).slice(2, 4));
    expect(search("page=2")).toMatchObject({ total: 7, page: 2, results: [] });
  });

  it.each(["all=x", "any=x", "not=x", "regex=x", "from=2008&all=x"])("cannot search: %s", (query) => {
    expect(() => search(query)).toThrow(SearchUnavailable);
  });

  it.each([
    ["page_size=51", "page_size"],
    ["page=0", "page"],
    ["from=2010&to=2008", "from"],
    ["sort=best", "sort"],
    ["q=x", "q"],
    ["page=1&page=2", "page"],
  ])("refuses %s like the API's 422, naming %s", (query, key) => {
    const error = (() => {
      try {
        search(query);
      } catch (e) {
        return e;
      }
      return null;
    })();
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(422);
    expect((error as ApiError).body).toMatchObject({ detail: [{ loc: ["query", key] }] });
  });
});

describe("archiveDocument", () => {
  it("answers with the exported document, earlier and later links included", () => {
    const first = archive.documents[0]!;
    expect(archiveDocument(archive, first.id)).toBe(first);
    expect(first.prev_id).toBeNull();
    expect(first.next_id).toBe(archive.documents[1]!.id);
  });

  it("answers an id it does not have like the API: 404", () => {
    expect(() => archiveDocument(archive, "nope")).toThrow(
      expect.objectContaining({ status: 404 }) as Error,
    );
  });
});

describe("loadArchive", () => {
  afterEach(forgetArchive);
  const answer = (body: unknown, status = 200) =>
    Promise.resolve(new Response(JSON.stringify(body), { status }));

  it("fetches the file once for every caller", async () => {
    const fetchStub = vi.fn(() => answer(archive));
    vi.stubGlobal("fetch", fetchStub);
    const [a, b] = await Promise.all([loadArchive("/x/archive.json"), loadArchive("/x/archive.json")]);
    expect(a).toEqual(archive);
    expect(b).toBe(a);
    expect(fetchStub).toHaveBeenCalledTimes(1);
    expect(fetchStub).toHaveBeenCalledWith("/x/archive.json");
  });

  it("forgets a failure, so a retry fetches again", async () => {
    const fetchStub = vi
      .fn()
      .mockImplementationOnce(() => Promise.reject(new TypeError("Failed to fetch")))
      .mockImplementationOnce(() => answer(archive));
    vi.stubGlobal("fetch", fetchStub);
    await expect(loadArchive("/a.json")).rejects.toBeInstanceOf(NetworkError);
    await expect(loadArchive("/a.json")).resolves.toEqual(archive);
  });

  it("keeps the status of a missing file", async () => {
    vi.stubGlobal("fetch", vi.fn(() => answer(null, 404)));
    await expect(loadArchive("/a.json")).rejects.toMatchObject({ status: 404 });
  });

  it("refuses a file of another version", async () => {
    vi.stubGlobal("fetch", vi.fn(() => answer({ ...archive, version: 2 })));
    await expect(loadArchive("/a.json")).rejects.toThrow("archive version 2");
  });
});
