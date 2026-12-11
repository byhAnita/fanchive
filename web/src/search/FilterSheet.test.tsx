import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import zh from "../i18n/zh.json";
import { SOURCES, page } from "../test/fixtures";
import { renderRoute, stubApi } from "../test/render";

async function openSheet(url: string) {
  stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page([])] });
  const view = renderRoute(url);
  await screen.findByText(zh["results.empty.title"]);
  fireEvent.click(screen.getByRole("button", { name: new RegExp(zh["search.filters"]) }));
  return { ...view, sheet: screen.getByRole("dialog") };
}

describe("FilterSheet", () => {
  it("shows the source filter and hides those with one value or the same split", async () => {
    const { sheet } = await openSheet("/search?all=a");
    expect(within(sheet).getByRole("group", { name: zh["sheet.sources"] })).toBeDefined();
    expect(within(sheet).getAllByRole("checkbox").map((c) => c.closest("label")?.textContent)).toEqual([
      "blog-zh45",
      "mirror-zh31",
    ]);
    expect(within(sheet).queryByRole("group", { name: zh["sheet.platforms"] })).toBeNull();
    expect(within(sheet).queryByRole("group", { name: zh["sheet.roles"] })).toBeNull();
  });

  it("offers the years with documents", async () => {
    const { sheet } = await openSheet("/search?all=a");
    const from = within(sheet).getByRole("combobox", { name: zh["sheet.from"] });
    expect([...from.querySelectorAll("option")].map((o) => o.textContent)).toEqual([
      zh["sheet.anyYear"],
      "2007",
      "2008",
      "2018",
      "2026",
    ]);
  });

  it("keeps a URL year that has no documents selectable", async () => {
    const { sheet } = await openSheet("/search?from=2012");
    const from = within(sheet).getByRole<HTMLSelectElement>("combobox", { name: zh["sheet.from"] });
    expect(from.value).toBe("2012");
  });

  it("changes nothing until Apply, then writes the URL with the page reset", async () => {
    const { sheet, router } = await openSheet("/search?all=a&page=4");
    fireEvent.change(within(sheet).getByRole("combobox", { name: zh["sheet.from"] }), { target: { value: "2007" } });
    fireEvent.change(within(sheet).getByRole("combobox", { name: zh["sheet.to"] }), { target: { value: "2008" } });
    fireEvent.click(within(sheet).getByRole("checkbox", { name: /blog-zh/ }));
    fireEvent.click(within(sheet).getByRole("radio", { name: zh["results.sort.oldest"] }));
    fireEvent.change(within(sheet).getByRole("textbox", { name: new RegExp(zh["sheet.any"]) }), {
      target: { value: "x\u3000y" },
    });
    fireEvent.change(within(sheet).getByRole("textbox", { name: new RegExp(zh["sheet.not"]) }), {
      target: { value: "z" },
    });
    fireEvent.change(within(sheet).getByRole("textbox", { name: new RegExp(zh["sheet.regex"]) }), {
      target: { value: "a|b" },
    });
    expect(router.state.location.search).toBe("?all=a&page=4");
    fireEvent.click(within(sheet).getByRole("button", { name: zh["sheet.apply"] }));
    await waitFor(() =>
      expect(router.state.location.search).toBe(
        "?all=a&any=x&any=y&not=z&regex=a%7Cb&from=2007&to=2008&source=blog&sort=oldest",
      ),
    );
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("closes without applying on Escape", async () => {
    // on page 2, so applying (which resets the page) would show in the URL
    const { sheet, router } = await openSheet("/search?all=a&page=2");
    fireEvent.click(within(sheet).getByRole("checkbox", { name: /blog-zh/ }));
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(router.state.location.search).toBe("?all=a&page=2");
  });

  it("clears the sheet's fields but keeps the search words", async () => {
    const { sheet, router } = await openSheet("/search?all=a&any=b&regex=c&from=2007&source=blog&sort=oldest");
    fireEvent.click(within(sheet).getByRole("button", { name: zh["sheet.clear"] }));
    fireEvent.click(within(sheet).getByRole("button", { name: zh["sheet.apply"] }));
    await waitFor(() => expect(router.state.location.search).toBe("?all=a&sort=oldest"));
  });

  it("offers the ranking only with text, and hides any / not / regex while it is chosen", async () => {
    const plain = await openSheet("/search?from=2007");
    expect(within(plain.sheet).queryByRole("radio", { name: zh["results.sort.semantic"] })).toBeNull();
    plain.unmount();

    const { sheet } = await openSheet("/search?all=a&any=b");
    const words = () => within(sheet).queryByRole("textbox", { name: new RegExp(zh["sheet.any"]) });
    expect(words()).not.toBeNull();
    expect(within(sheet).queryByText(zh["sheet.rankedNote"])).toBeNull();
    fireEvent.click(within(sheet).getByRole("radio", { name: zh["results.sort.semantic"] }));
    expect(words()).toBeNull();
    expect(within(sheet).queryByRole("textbox", { name: new RegExp(zh["sheet.regex"]) })).toBeNull();
    expect(within(sheet).getByText(zh["sheet.rankedNote"])).toBeDefined();
  });

  it("into the ranking: all terms become q and any / not / regex go", async () => {
    const { sheet, router } = await openSheet("/search?all=a&all=b&any=c&regex=d&from=2007&page=3");
    fireEvent.click(within(sheet).getByRole("radio", { name: zh["results.sort.semantic"] }));
    fireEvent.click(within(sheet).getByRole("button", { name: zh["sheet.apply"] }));
    await waitFor(() => expect(router.state.location.search).toBe("?q=a+b&from=2007&sort=semantic"));
  });

  it("out of the ranking: q becomes all terms", async () => {
    const { sheet, router } = await openSheet("/search?q=a+b&sort=semantic&page=2");
    expect(within(sheet).getByRole<HTMLInputElement>("radio", { name: zh["results.sort.semantic"] }).checked).toBe(true);
    fireEvent.click(within(sheet).getByRole("radio", { name: zh["results.sort.oldest"] }));
    fireEvent.click(within(sheet).getByRole("button", { name: zh["sheet.apply"] }));
    await waitFor(() => expect(router.state.location.search).toBe("?all=a&all=b&sort=oldest"));
  });

  it("marks the filter button when a sheet field is set", async () => {
    stubApi({ "/api/sources": [200, SOURCES], "/api/search": [200, page([])] });
    renderRoute("/search?all=a&not=b");
    expect((await screen.findByRole("button", { name: zh["search.filtersOn"] })).textContent).toContain(
      zh["search.filters"],
    );
  });
});
