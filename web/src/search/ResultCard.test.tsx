import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import zh from "../i18n/zh.json";
import { SOURCES, result } from "../test/fixtures";
import { renderApp } from "../test/render";
import { ResultCard } from "./ResultCard";

const ELLIPSIS = "\u2026";

describe("ResultCard", () => {
  it("marks exactly the hit segments, in title and snippet", () => {
    const { container } = renderApp(
      <ResultCard
        result={result({
          title: [
            { text: "T", hit: false },
            { text: "hit1", hit: true },
          ],
          snippet: {
            segments: [
              { text: "a ", hit: false },
              { text: "hit2", hit: true },
              { text: " b", hit: false },
            ],
            cut_before: false,
            cut_after: false,
          },
        })}
        sources={SOURCES}
        from="/search"
      />,
    );
    expect([...container.querySelectorAll("mark")].map((m) => m.textContent)).toEqual(["hit1", "hit2"]);
    expect(container.textContent).toContain("a hit2 b");
    expect(container.textContent).not.toContain(ELLIPSIS);
  });

  it("draws an ellipsis only where the snippet was cut", () => {
    const make = (cut_before: boolean, cut_after: boolean) =>
      renderApp(
        <ResultCard
          result={result({ snippet: { segments: [{ text: "mid", hit: false }], cut_before, cut_after } })}
          sources={SOURCES}
          from="/search"
        />,
      ).container;
    expect(make(true, false).textContent).toContain(`${ELLIPSIS}mid`);
    expect(make(true, false).textContent).not.toContain(`mid${ELLIPSIS}`);
    expect(make(false, true).textContent).toContain(`mid${ELLIPSIS}`);
    expect(make(false, true).textContent).not.toContain(`${ELLIPSIS}mid`);
  });

  it("shows the source by name, the Beijing date, and links the document with the way back", () => {
    renderApp(<ResultCard result={result({ source_key: "mirror" })} sources={SOURCES} from="/search?all=x" />);
    const link = screen.getByRole("link");
    expect(link.getAttribute("href")).toBe("/d/00000000-0000-0000-0000-000000000001");
    expect(link.textContent).toContain("mirror-zh");
    expect(link.textContent).toContain("2008-10-07 20:38");
  });

  it("colours the card by platform through a CSS variable with the grey fallback", () => {
    renderApp(<ResultCard result={result({ platform: "weibo" })} sources={SOURCES} from="/search" />);
    expect(screen.getByRole("link").style.getPropertyValue("--src")).toBe(
      "var(--src-weibo, var(--src-unknown))",
    );
  });

  it("shows photo and video chips only when there are some", () => {
    const { container } = renderApp(
      <ResultCard result={result({ image_count: 3, video_count: 0 })} sources={SOURCES} from="/search" />,
    );
    expect(container.textContent).toContain(zh["card.photos"].replace("{n}", "3"));
    expect(container.textContent).not.toContain(zh["card.videos"].replace("{n}", "0"));
  });

  it("says no text for a result with no title, snippet or media, and only then", () => {
    const empty = { segments: [], cut_before: false, cut_after: false };
    const bare = renderApp(<ResultCard result={result({ snippet: empty })} sources={SOURCES} from="/s" />);
    expect(bare.container.textContent).toContain(zh["card.noText"]);
    bare.unmount();
    const photos = renderApp(
      <ResultCard result={result({ snippet: empty, image_count: 2 })} sources={SOURCES} from="/s" />,
    );
    expect(photos.container.textContent).not.toContain(zh["card.noText"]);
  });
});
