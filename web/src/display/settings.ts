// Display settings (DESIGN 9.2 7b): theme, text size and UI language, kept on
// the device. The boot script in index.html applies the same rules before the
// first paint; display.test.ts runs that script against this module.

export type ThemeChoice = "system" | "light" | "dark";
export type TextChoice = "standard" | "large";
export type Lang = "zh" | "en";

export interface Display {
  theme: ThemeChoice;
  text: TextChoice;
  lang: Lang;
}

export interface HtmlAttributes {
  "data-scheme": "light" | "dark";
  "data-text": TextChoice;
  lang: "zh-CN" | "en";
}

export const STORAGE_KEY = "fanchive:display";

export const DEFAULTS: Display = { theme: "system", text: "standard", lang: "zh" };

const THEMES: readonly ThemeChoice[] = ["system", "light", "dark"];
const TEXTS: readonly TextChoice[] = ["standard", "large"];
const LANGS: readonly Lang[] = ["zh", "en"];

function pick<T extends string>(allowed: readonly T[], value: unknown, fallback: T): T {
  return allowed.find((a) => a === value) ?? fallback;
}

/** The stored value, field by field: anything missing or unknown takes its default. */
export function parseDisplay(raw: string | null): Display {
  let stored: unknown = null;
  try {
    stored = JSON.parse(raw ?? "null");
  } catch {
    stored = null;
  }
  const s = (typeof stored === "object" && stored !== null ? stored : {}) as Record<string, unknown>;
  return {
    theme: pick(THEMES, s.theme, DEFAULTS.theme),
    text: pick(TEXTS, s.text, DEFAULTS.text),
    lang: pick(LANGS, s.lang, DEFAULTS.lang),
  };
}

export function htmlAttributes(display: Display, prefersDark: boolean): HtmlAttributes {
  const dark = display.theme === "dark" || (display.theme === "system" && prefersDark);
  return {
    "data-scheme": dark ? "dark" : "light",
    "data-text": display.text,
    lang: display.lang === "en" ? "en" : "zh-CN",
  };
}

export const DARK_QUERY = "(prefers-color-scheme: dark)";

export function prefersDark(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia(DARK_QUERY).matches;
}

export function applyDisplay(root: HTMLElement, display: Display, dark: boolean): void {
  const attributes = htmlAttributes(display, dark);
  root.setAttribute("data-scheme", attributes["data-scheme"]);
  root.setAttribute("data-text", attributes["data-text"]);
  root.setAttribute("lang", attributes.lang);
}

export function loadDisplay(storage: Storage): Display {
  try {
    return parseDisplay(storage.getItem(STORAGE_KEY));
  } catch {
    return DEFAULTS; // storage blocked (private mode on some browsers)
  }
}

export function saveDisplay(storage: Storage, display: Display): void {
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(display));
  } catch {
    // Storage blocked: the choice holds for this visit only.
  }
}

/** The scheme on screen: the stored choice, or the system's while it is "system". */
export type Scheme = HtmlAttributes["data-scheme"];

/**
 * What each header button gives (DESIGN 9.3): the opposite of what is on
 * screen. The theme button works from the scheme shown, so its first tap
 * while following the system leaves "system" for good.
 */
export function toggleTheme(scheme: Scheme): ThemeChoice {
  return scheme === "dark" ? "light" : "dark";
}

export function toggleText(text: TextChoice): TextChoice {
  return text === "large" ? "standard" : "large";
}

export function toggleLang(lang: Lang): Lang {
  return lang === "en" ? "zh" : "en";
}
