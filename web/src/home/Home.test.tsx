import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SOURCES, page } from "../test/fixtures";
import { renderRoute, stubApi } from "../test/render";

async function searchFromHome(text: string) {
  stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page([])] });
  const { router } = renderRoute("/");
  const box = await screen.findByRole("searchbox");
  fireEvent.change(box, { target: { value: text } });
  fireEvent.submit(box.closest("form")!);
  await waitFor(() => expect(router.state.location.pathname).toBe("/search"));
  return router.state.location.search;
}

describe("Home search box", () => {
  it("searches the typed text ranked by relevance, as typed (DESIGN 10.1 step 3)", async () => {
    expect(await searchFromHome(" a\u3000b ")).toBe("?q=a%E3%80%80b&sort=semantic");
  });

  it("opens everything oldest first when empty", async () => {
    expect(await searchFromHome("  ")).toBe("?sort=oldest");
  });
});
