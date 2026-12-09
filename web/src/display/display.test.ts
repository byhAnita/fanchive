// @vitest-environment-options {"runScripts": "dangerously"}
import { describe, expect, it } from "vitest";
import indexHtml from "../../index.html?raw";
import {
  DEFAULTS,
  STORAGE_KEY,
  applyDisplay,
  htmlAttributes,
  parseDisplay,
  toggleLang,
  toggleText,
  toggleTheme,
} from "./settings";

describe("parseDisplay", () => {
  it("gives the defaults for nothing stored or junk", () => {
    for (const raw of [null, "", "not json", "null", "[]", '"dark"', "42"]) {
      expect(parseDisplay(raw)).toEqual(DEFAULTS);
    }
  });

  it("keeps each valid field and defaults each unknown one", () => {
    expect(parseDisplay('{"theme":"dark","text":"huge","lang":"en"}')).toEqual({
      theme: "dark",
      text: "standard",
      lang: "en",
    });
    expect(parseDisplay('{"theme":"neon","text":"large","lang":"fr"}')).toEqual({
      theme: "system",
      text: "large",
      lang: "zh",
    });
  });
});

describe("htmlAttributes", () => {
  it("follows the system only when the theme is system", () => {
    const base = { ...DEFAULTS };
    expect(htmlAttributes({ ...base, theme: "system" }, true)["data-scheme"]).toBe("dark");
    expect(htmlAttributes({ ...base, theme: "system" }, false)["data-scheme"]).toBe("light");
    expect(htmlAttributes({ ...base, theme: "light" }, true)["data-scheme"]).toBe("light");
    expect(htmlAttributes({ ...base, theme: "dark" }, false)["data-scheme"]).toBe("dark");
  });

  it("maps the language to an HTML lang tag", () => {
    expect(htmlAttributes({ ...DEFAULTS, lang: "zh" }, false).lang).toBe("zh-CN");
    expect(htmlAttributes({ ...DEFAULTS, lang: "en" }, false).lang).toBe("en");
  });
});

// The boot script in index.html cannot import settings.ts, so this runs the
// script's own text and compares it with the module (a differential test).
function bootScript(): string {
  const open = indexHtml.indexOf("<script data-boot>");
  expect(open).toBeGreaterThanOrEqual(0);
  const start = open + "<script data-boot>".length;
  return indexHtml.slice(start, indexHtml.indexOf("</script>", start));
}

/**
 * A matchMedia for the script's own realm. jsdom runs inline scripts in its inner
 * window, which the test's `window` (and vi.stubGlobal) cannot patch, so the stub
 * is itself a script run just before the boot script.
 */
function matchMediaStub(prefersDark: boolean | null): string {
  if (prefersDark === null) {
    return "window.matchMedia = undefined;";
  }
  return (
    "window.matchMedia = function (q) { return { matches: " +
    String(prefersDark) +
    ' && q === "(prefers-color-scheme: dark)" }; };'
  );
}

/** Run the text as the browser does: as an inline <script> element. */
function execute(code: string): void {
  const script = document.createElement("script");
  script.textContent = code;
  document.head.appendChild(script);
  script.remove();
}

function runBoot(stored: string | null, prefersDark: boolean) {
  window.localStorage.clear();
  if (stored !== null) {
    window.localStorage.setItem(STORAGE_KEY, stored);
  }
  const root = document.documentElement;
  for (const name of ["data-scheme", "data-text", "lang"]) {
    root.removeAttribute(name);
  }
  execute(matchMediaStub(prefersDark));
  execute(bootScript());
  return {
    "data-scheme": root.getAttribute("data-scheme"),
    "data-text": root.getAttribute("data-text"),
    lang: root.getAttribute("lang"),
  };
}

const STORED = [
  null,
  "not json",
  "[]",
  '"dark"',
  "{}",
  '{"theme":"dark"}',
  '{"theme":"light"}',
  '{"theme":"system"}',
  '{"theme":"neon","text":"huge","lang":"fr"}',
  '{"theme":"light","text":"large","lang":"en"}',
  '{"theme":"dark","text":"large","lang":"zh"}',
  '{"text":"large"}',
  '{"lang":"en"}',
];

describe("boot script in index.html", () => {
  it.each(STORED.flatMap((stored) => [true, false].map((dark) => [stored, dark] as const)))(
    "agrees with settings.ts for %s (system dark: %s)",
    (stored, dark) => {
      expect(runBoot(stored, dark)).toEqual(htmlAttributes(parseDisplay(stored), dark));
    },
  );

  it("survives a browser without matchMedia", () => {
    window.localStorage.clear();
    execute(matchMediaStub(null));
    execute(bootScript());
    expect(document.documentElement.getAttribute("data-scheme")).toBe("light");
  });
});

describe("applyDisplay", () => {
  it("sets the three attributes the CSS reads", () => {
    const root = document.createElement("html");
    applyDisplay(root, { theme: "dark", text: "large", lang: "en" }, false);
    expect(root.getAttribute("data-scheme")).toBe("dark");
    expect(root.getAttribute("data-text")).toBe("large");
    expect(root.getAttribute("lang")).toBe("en");
  });
});

describe("header toggles (DESIGN 9.3)", () => {
  it("each gives the opposite of what is on screen", () => {
    expect(toggleTheme("light")).toBe("dark");
    expect(toggleTheme("dark")).toBe("light");
    expect(toggleText("standard")).toBe("large");
    expect(toggleText("large")).toBe("standard");
    expect(toggleLang("zh")).toBe("en");
    expect(toggleLang("en")).toBe("zh");
  });
});
