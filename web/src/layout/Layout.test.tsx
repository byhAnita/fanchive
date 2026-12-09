import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { STORAGE_KEY, parseDisplay } from "../display/settings";
import en from "../i18n/en.json";
import zh from "../i18n/zh.json";
import { SOURCES } from "../test/fixtures";
import { renderRoute, stubApi } from "../test/render";
import { GLYPHS } from "../ui/Glyph";

function settings() {
  return within(screen.getByRole("navigation", { name: zh["header.settings"] }));
}

function stored() {
  return parseDisplay(window.localStorage.getItem(STORAGE_KEY));
}

/** A system scheme the test can flip, as an iPhone does at sunset. */
function stubSystem(dark: boolean) {
  const listeners = new Set<() => void>();
  const query = {
    matches: dark,
    addEventListener: (_: string, fn: () => void) => listeners.add(fn),
    removeEventListener: (_: string, fn: () => void) => listeners.delete(fn),
  };
  vi.stubGlobal("matchMedia", () => query);
  return (next: boolean) => {
    query.matches = next;
    act(() => listeners.forEach((fn) => fn()));
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("header buttons (DESIGN 9.3)", () => {
  it("switches the theme at once, keeps it, and then offers the other one", () => {
    stubApi({ "/api/sources": [200, SOURCES] });
    renderRoute("/");
    const toDark = settings().getByRole("button", { name: zh["header.toDark"] });
    expect(toDark.textContent).toBe(GLYPHS.dark);
    fireEvent.click(toDark);
    expect(document.documentElement.getAttribute("data-scheme")).toBe("dark");
    expect(stored().theme).toBe("dark");
    const toLight = settings().getByRole("button", { name: zh["header.toLight"] });
    expect(toLight.textContent).toBe(GLYPHS.light);
    fireEvent.click(toLight);
    expect(document.documentElement.getAttribute("data-scheme")).toBe("light");
    expect(stored().theme).toBe("light");
  });

  it("follows the system until the first tap, offering the opposite of what is shown", () => {
    stubApi({ "/api/sources": [200, SOURCES] });
    const setSystem = stubSystem(true);
    renderRoute("/");
    expect(document.documentElement.getAttribute("data-scheme")).toBe("dark");
    expect(settings().getByRole("button", { name: zh["header.toLight"] })).toBeDefined();
    setSystem(false);
    expect(document.documentElement.getAttribute("data-scheme")).toBe("light");
    fireEvent.click(settings().getByRole("button", { name: zh["header.toDark"] }));
    expect(stored().theme).toBe("dark");
    // the choice now holds against the system
    setSystem(false);
    expect(document.documentElement.getAttribute("data-scheme")).toBe("dark");
  });

  it("enlarges the text and back, showing A+ then A", () => {
    stubApi({ "/api/sources": [200, SOURCES] });
    renderRoute("/");
    const larger = settings().getByRole("button", { name: zh["header.toLarge"] });
    expect(larger.textContent).toBe("A+");
    fireEvent.click(larger);
    expect(document.documentElement.getAttribute("data-text")).toBe("large");
    expect(stored().text).toBe("large");
    const standard = settings().getByRole("button", { name: zh["header.toStandard"] });
    expect(standard.textContent).toBe("A");
    fireEvent.click(standard);
    expect(document.documentElement.getAttribute("data-text")).toBe("standard");
  });

  it("switches the UI language both ways, EN then the zh glyph", () => {
    stubApi({ "/api/sources": [200, SOURCES] });
    renderRoute("/");
    const toEn = settings().getByRole("button", { name: zh["header.toEn"] });
    expect(toEn.textContent).toBe("EN");
    fireEvent.click(toEn);
    expect(document.documentElement.getAttribute("lang")).toBe("en");
    expect(stored().lang).toBe("en");
    const nav = within(screen.getByRole("navigation", { name: en["header.settings"] }));
    const toZh = nav.getByRole("button", { name: en["header.toZh"] });
    expect(toZh.textContent).toBe(GLYPHS.zh);
    fireEvent.click(toZh);
    expect(document.documentElement.getAttribute("lang")).toBe("zh-CN");
  });

  it("links to About from the same row, with no settings sheet left", () => {
    stubApi({ "/api/sources": [200, SOURCES] });
    renderRoute("/");
    const about = settings().getByRole("link", { name: zh["header.about"] });
    expect(about.getAttribute("href")).toBe("/about");
    expect(about.textContent).toBe(GLYPHS.about);
    expect(settings().getAllByRole("button")).toHaveLength(3);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
