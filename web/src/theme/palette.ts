// Every colour the app shows is derived here from a few fixed inputs: the pack
// colour, the two scheme grounds and one colour per platform (DESIGN 9.2 7b).
import { contrast, fitContrast } from "./contrast";

export type Scheme = "light" | "dark";

/** WCAG AA for normal text. */
export const MIN_TEXT = 4.5;

/** Also written in styles/global.css; a test keeps the two equal. */
export const SCHEMES: Record<Scheme, { bg: string; ink: string }> = {
  light: { bg: "#FFFFFF", ink: "#1A1A1A" },
  dark: { bg: "#121214", ink: "#ECECEC" },
};

const BLACK = "#000000";
const WHITE = "#FFFFFF";
const TOWARD: Record<Scheme, string> = { light: BLACK, dark: WHITE };

/** Sketch v2 (DESIGN 9.1): Weibo teal, blog navy. */
export const PLATFORM_COLORS: Record<string, string> = {
  weibo: "#1E7B72",
  sina_blog: "#2B4C7E",
};

/** A platform missing from the table shows grey, never another platform's colour. */
export const UNKNOWN_PLATFORM = "#808080";

/** Text on a fill of `color`: dark ink or white, whichever contrasts more. */
export function textOn(color: string): string {
  const ink = SCHEMES.light.ink;
  return contrast(ink, color) >= contrast(WHITE, color) ? ink : WHITE;
}

/** `color` made legible as text on the scheme's ground. */
export function textShade(color: string, scheme: Scheme): string {
  return fitContrast(color, SCHEMES[scheme].bg, TOWARD[scheme], MIN_TEXT);
}

export function platformColor(platform: string, scheme: Scheme): string {
  return textShade(PLATFORM_COLORS[platform] ?? UNKNOWN_PLATFORM, scheme);
}

/** CSS variables for the idol colour; global.css picks light or dark by scheme. */
export function idolVariables(color: string): Record<string, string> {
  return {
    "--idol": color,
    "--on-idol": textOn(color),
    "--idol-text-light": textShade(color, "light"),
    "--idol-text-dark": textShade(color, "dark"),
  };
}

/** Inline style for one element in a platform's colour (bars, tags). */
export function platformVariables(platform: string): Record<string, string> {
  return {
    "--src-light": platformColor(platform, "light"),
    "--src-dark": platformColor(platform, "dark"),
  };
}
