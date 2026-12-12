import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import zh from "../i18n/zh.json";
import { format } from "../i18n/messages";
import { SOURCES, documentOut } from "../test/fixtures";
import { renderRoute, stubApi } from "../test/render";
import { backHref, paragraphs } from "./DocumentPage";
import type { DocumentOut } from "../api/client";

const ID = "00000000-0000-0000-0000-000000000002";

function show(doc: DocumentOut | [number, unknown], state?: unknown) {
  const calls = stubApi({
    "/api/sources": [200, SOURCES],
    "/api/documents/": Array.isArray(doc) ? doc : [200, doc],
  });
  const view = renderRoute(`/d/${ID}`, "zh", state);
  return { ...view, calls };
}

describe("paragraphs", () => {
  it("splits at blank lines and keeps single line breaks", () => {
    expect(paragraphs("a\nb\n\nc\n \nd\u3000\n\n\n\ne")).toEqual(["a\nb", "c", "d\u3000", "e"]);
    expect(paragraphs("\n\nx\n\n")).toEqual(["x"]);
    expect(paragraphs("")).toEqual([]);
  });
});

describe("backHref", () => {
  it("goes back only to one of our results pages", () => {
    expect(backHref({ from: "/search?all=a" })).toBe("/search?all=a");
    expect(backHref({ from: "/check" })).toBe("/check");
    expect(backHref({ from: "/checkout" })).toBeNull();
    expect(backHref({ from: "https://evil.example/" })).toBeNull();
    expect(backHref({ from: 3 })).toBeNull();
    expect(backHref(null)).toBeNull();
  });
});

describe("DocumentPage", () => {
  it("asks for the document in the URL and shows it as paragraphs, dated in Beijing time", async () => {
    const { calls } = show(documentOut());
    await screen.findByRole("heading", { name: "Title" });
    expect(calls).toContain(`/api/documents/${ID}`);
    const texts = [...document.querySelectorAll("article p")].map((p) => p.textContent);
    expect(texts).toContain("First line\nsecond line");
    expect(texts).toContain("Next paragraph");
    expect(screen.getByText(format(zh["date.withZone"], { date: "2008-10-07 20:38" }))).toBeDefined();
    expect(await screen.findByText(format(zh["doc.source"], { source: "blog-zh" }))).toBeDefined();
    expect(screen.getByText(/Author/).textContent).toContain(zh["role.idol"]);
  });

  it("steps to the earlier and later post, keeping the way back", async () => {
    const { router } = show(documentOut(), { from: "/search?all=a" });
    const nav = await screen.findByRole("navigation", { name: zh["doc.nav"] });
    expect(within(nav).getByRole("link", { name: zh["doc.earlier"] }).getAttribute("href")).toBe(
      "/d/00000000-0000-0000-0000-000000000001",
    );
    expect(within(nav).getByRole("link", { name: zh["doc.later"] }).getAttribute("href")).toBe(
      "/d/00000000-0000-0000-0000-000000000003",
    );
    within(nav).getByRole("link", { name: zh["doc.later"] }).click();
    await screen.findByRole("link", { name: zh["doc.back"] });
    expect(router.state.location.state).toEqual({ from: "/search?all=a" });
    expect(screen.getByRole("link", { name: zh["doc.back"] }).getAttribute("href")).toBe("/search?all=a");
  });

  it("links back to the check when opened from it", async () => {
    show(documentOut(), { from: "/check" });
    const back = await screen.findByRole("link", { name: zh["doc.backCheck"] });
    expect(back.getAttribute("href")).toBe("/check");
  });

  it("offers only the earlier post at the latest one", async () => {
    show(documentOut({ next_id: null }));
    const nav = await screen.findByRole("navigation", { name: zh["doc.nav"] });
    expect(within(nav).getByRole("link", { name: zh["doc.earlier"] })).toBeDefined();
    expect(within(nav).queryByRole("link", { name: zh["doc.later"] })).toBeNull();
    expect(within(nav).getByText(zh["doc.last"])).toBeDefined();
  });

  it("says where the chain ends", async () => {
    show(documentOut({ prev_id: null, next_id: null }));
    await screen.findByText(zh["doc.first"]);
    expect(screen.getByText(zh["doc.last"])).toBeDefined();
    expect(screen.getByRole("link", { name: zh["doc.home"] }).getAttribute("href")).toBe("/");
  });

  it("shows the photo box for images and videos, not for emoticons", async () => {
    show(
      documentOut({
        media: [
          { type: "image", url: "http://i/1", archive_url: null, local_path: null, caption: null },
          { type: "image", url: "http://i/2", archive_url: null, local_path: null, caption: null },
          { type: "emoticon", url: "http://i/3", archive_url: null, local_path: null, caption: null },
          { type: "video", url: "http://i/4", archive_url: null, local_path: null, caption: null },
        ],
      }),
    );
    const photos = await screen.findByText(
      [format(zh["card.photos"], { n: 2 }), format(zh["card.videos"], { n: 1 })].join(zh["list.separator"]),
    );
    expect(photos).toBeDefined();
    expect(screen.getByRole("link", { name: zh["doc.seePhotos"] }).getAttribute("href")).toBe("https://blog.example/2");
  });

  it("has no photo box without photos or videos, and no image elements ever", async () => {
    show(
      documentOut({
        media: [{ type: "emoticon", url: "http://i/3", archive_url: null, local_path: null, caption: null }],
      }),
    );
    await screen.findByRole("heading", { name: "Title" });
    expect(screen.queryByRole("link", { name: zh["doc.seePhotos"] })).toBeNull();
    expect(document.querySelectorAll("img")).toHaveLength(0);
  });

  it("links the archived copy only when there is one", async () => {
    const first = show(documentOut());
    await screen.findByRole("link", { name: zh["doc.original"] });
    expect(screen.queryByText(zh["doc.archive"])).toBeNull();
    first.unmount();
    show(documentOut({ archive_url: "https://web.archive.org/x" }));
    expect((await screen.findByRole("link", { name: zh["doc.archive"] })).getAttribute("href")).toBe(
      "https://web.archive.org/x",
    );
  });

  it("draws no link for a URL that is not http(s)", async () => {
    show(documentOut({ url: "javascript:alert(1)", media: [
      { type: "image", url: "http://i/1", archive_url: null, local_path: null, caption: null },
    ] }));
    await screen.findByRole("heading", { name: "Title" });
    expect(screen.queryByRole("link", { name: zh["doc.original"] })).toBeNull();
    expect(screen.queryByRole("link", { name: zh["doc.seePhotos"] })).toBeNull();
    expect([...document.querySelectorAll("a")].some((a) => a.getAttribute("href")?.startsWith("javascript"))).toBe(false);
  });

  it("shows the privacy note instead of withheld text", async () => {
    show(documentOut({ text: null, text_withheld: true }));
    await screen.findByText(zh["doc.withheld"]);
  });

  it("is not found on 404 and on a malformed id (422)", async () => {
    const first = show([404, { detail: "Not Found" }]);
    expect((await screen.findByRole("alert")).textContent).toContain(zh["error.notFound.title"]);
    first.unmount();
    show([422, { detail: [{ loc: ["path", "doc_id"], msg: "m", type: "uuid_parsing" }] }]);
    expect((await screen.findByRole("alert")).textContent).toContain(zh["error.notFound.title"]);
  });

  it("says the archive is not answering on a database 503, with a retry", async () => {
    show([503, { detail: "d", type: "database_unavailable" }]);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(zh["error.database.title"]);
    expect(within(alert).getByRole("button", { name: zh["error.retry"] })).toBeDefined();
  });
});
