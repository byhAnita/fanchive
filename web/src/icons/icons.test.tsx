import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import raw from "../generated/pack.json";
import { ICONS, iconFor } from "./index";

describe("icons", () => {
  // DESIGN 9.2 7a: the pack names its icon; the web app is the one list of icons.
  it("ships the icon the generated pack names", () => {
    expect(Object.keys(ICONS)).toContain(raw.theme.icon);
    expect(iconFor(raw.theme.icon)).toBeDefined();
  });

  it("has no icon for an unknown name", () => {
    expect(iconFor("no-such-icon")).toBeUndefined();
  });

  it("draws every icon in currentColor and hides it from screen readers", () => {
    for (const Icon of Object.values(ICONS)) {
      const { container } = render(<Icon />);
      const svg = container.querySelector("svg");
      expect(svg?.getAttribute("stroke")).toBe("currentColor");
      expect(svg?.getAttribute("aria-hidden")).toBe("true");
    }
  });
});
