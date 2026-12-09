import { cleanup, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PACK, factsShownOn } from "../pack";
import type { WebPack } from "../pack";
import { renderApp } from "../test/render";
import { Cover } from "./Cover";

/** The real pack with every fact key renamed: picking facts by key would fail. */
function renamedKeys(pack: WebPack): WebPack {
  return {
    ...pack,
    profile: {
      ...pack.profile,
      facts: pack.profile.facts.map((fact, i) => ({ ...fact, key: `k${i}` })),
    },
  };
}

describe("Cover", () => {
  it("has a pack with title, cover and about facts to test with", () => {
    expect(factsShownOn(PACK, "title").length).toBeGreaterThan(0);
    expect(factsShownOn(PACK, "cover").length).toBeGreaterThan(0);
    expect(factsShownOn(PACK, "about").length).toBeGreaterThan(0);
  });

  it("makes the heading from the title facts, in pack order, chosen by shown_on", () => {
    const pack = renamedKeys(PACK);
    renderApp(<Cover pack={pack} />);
    const heading = screen.getByRole("heading", { level: 1 });
    expect([...heading.children].map((c) => c.textContent)).toEqual(
      factsShownOn(pack, "title").map((f) => f.value.zh),
    );
  });

  it("lists the cover facts and none of the about facts", () => {
    const { container } = renderApp(<Cover pack={renamedKeys(PACK)} />);
    const terms = [...container.querySelectorAll("dt")].map((dt) => dt.textContent);
    expect(terms).toEqual(factsShownOn(PACK, "cover").map((f) => (f.emoji ?? "") + f.label.zh));
  });

  it("puts each cover fact's pack emoji before its label, hidden from screen readers", () => {
    const { container } = renderApp(<Cover pack={PACK} />);
    const facts = factsShownOn(PACK, "cover");
    expect(facts.every((f) => f.emoji !== null)).toBe(true);
    const shown = [...container.querySelectorAll("dt")].map(
      (dt) => dt.querySelector('[aria-hidden="true"]')?.textContent,
    );
    expect(shown).toEqual(facts.map((f) => f.emoji));
    // a fact without one shows its label alone, with no empty marker
    const facts0 = PACK.profile.facts.map((f) => ({ ...f, emoji: null }));
    const bare = { ...PACK, profile: { ...PACK.profile, facts: facts0 } };
    cleanup();
    const again = renderApp(<Cover pack={bare} />);
    expect(again.container.querySelectorAll('dt [aria-hidden="true"]').length).toBe(0);
  });

  it("shows English labels, and the zh value where the pack has no English", () => {
    const { container } = renderApp(<Cover pack={PACK} />, "en");
    const values = [...container.querySelectorAll("dd")].map((dd) => dd.textContent);
    expect(values).toEqual(factsShownOn(PACK, "cover").map((f) => f.value.en ?? f.value.zh));
    const terms = [...container.querySelectorAll("dt")].map((dt) => dt.textContent);
    expect(terms).toEqual(factsShownOn(PACK, "cover").map((f) => (f.emoji ?? "") + f.label.en));
  });

  it("links each source of the shown facts once", () => {
    const { container } = renderApp(<Cover pack={PACK} />);
    const shown = [...factsShownOn(PACK, "title"), ...factsShownOn(PACK, "cover")];
    const ids = [...new Set(shown.map((f) => f.source))];
    const links = within(container.querySelector("p")!).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual(
      ids.map((id) => PACK.profile.sources.find((s) => s.id === id)!.url),
    );
  });

  it("draws the pack's icon as decoration", () => {
    const { container } = renderApp(<Cover pack={PACK} />);
    const icons = container.querySelectorAll("svg[aria-hidden='true']");
    expect(icons.length).toBeGreaterThan(0);
  });
});
