import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { STORAGE_KEY, parseDisplay } from "../display/settings";
import en from "../i18n/en.json";
import zh from "../i18n/zh.json";
import { renderApp } from "../test/render";
import { DisplaySheet } from "./DisplaySheet";

describe("DisplaySheet", () => {
  it("applies a choice at once and keeps it on the device", () => {
    renderApp(<DisplaySheet onClose={() => {}} />);
    fireEvent.click(screen.getByLabelText(zh["display.theme.dark"]));
    expect(document.documentElement.getAttribute("data-scheme")).toBe("dark");
    fireEvent.click(screen.getByLabelText(zh["display.text.large"]));
    expect(document.documentElement.getAttribute("data-text")).toBe("large");
    expect(parseDisplay(window.localStorage.getItem(STORAGE_KEY))).toEqual({
      theme: "dark",
      text: "large",
      lang: "zh",
    });
  });

  it("switches the UI language", () => {
    renderApp(<DisplaySheet onClose={() => {}} />);
    fireEvent.click(screen.getByLabelText(zh["display.lang.en"]));
    expect(screen.getByRole("heading", { name: en["display.title"] })).toBeDefined();
    expect(document.documentElement.getAttribute("lang")).toBe("en");
  });

  it("closes on Escape, on Done and on the backdrop, not on the sheet itself", () => {
    const onClose = vi.fn();
    renderApp(<DisplaySheet onClose={onClose} />);
    fireEvent.click(screen.getByRole("dialog"));
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.keyDown(window, { key: "Escape" });
    fireEvent.click(screen.getByRole("button", { name: zh["display.close"] }));
    fireEvent.click(screen.getByRole("dialog").parentElement!);
    expect(onClose).toHaveBeenCalledTimes(3);
  });
});
