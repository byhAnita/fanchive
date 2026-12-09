// Every colour the app shows is derived here from the pack colour, a few fixed
// neutral bases and one colour per platform (DESIGN 9.2 "7b colour pass").
// vitePlugin.ts writes the result into index.html as one <style> block, so the
// page has its colours before any script runs.
import { contrast, mix } from "./contrast.ts";

export type Scheme = "light" | "dark";
export const SCHEME_NAMES: readonly Scheme[] = ["light", "dark"];

/** WCAG 1.4.3, normal text. */
export const MIN_TEXT = 4.5;
/** WCAG 1.4.11, bars, borders and other marks that are not text. */
export const MIN_MARK = 3;
/** Text on the cover gradient: a margin over MIN_TEXT at both ends. */
export const MIN_COVER = 5;

const BLACK = "#000000";
const WHITE = "#FFFFFF";

/**
 * Neutral bases per scheme, each tinted a fraction toward the pack colour, so a
 * blue pack gets cool paper and an orange one warm paper. `away` is the colour
 * text moves toward to gain contrast on this scheme's grounds.
 */
const BASES = {
  light: { ground: WHITE, ink: "#141414", away: BLACK },
  dark: { ground: "#121212", ink: "#F0F0F0", away: WHITE },
} as const;

const TINT: Record<Scheme, { bg: number; surface: number; line: number; ink: number }> = {
  light: { bg: 0.04, surface: 0.1, line: 0.22, ink: 0.06 },
  dark: { bg: 0.07, surface: 0.13, line: 0.2, ink: 0.06 },
};

/**
 * The control ground (DESIGN 9.3): the page ground moved this far toward the
 * pack colour. UI text and idol marks are fitted on it too.
 */
const TINT_FILL: Record<Scheme, number> = { light: 0.16, dark: 0.22 };
/** Control borders: as faint as they can be and still show on bg and surface. */
export const MIN_LINE = 1.8;

/** How far the light cover may deepen toward black, at most. */
const COVER_DEEPEN = 0.2;
/** How far the dark cover's far end moves on toward the ground. */
const COVER_FADE = 0.35;
/** Snowflakes must differ this much from both cover ends (before CSS opacity). */
export const MIN_FLAKE = 1.5;

/** Sketch v2 (DESIGN 9.1): Weibo teal, blog navy. */
export const PLATFORM_COLORS: Record<string, string> = {
  weibo: "#1E7B72",
  sina_blog: "#2B4C7E",
};

/** A platform missing from the table shows grey, never another platform's colour. */
/** Error messages: a red fitted like every text colour, the same for every pack. */
export const ERROR_COLOR = "#C62828";

export const UNKNOWN_PLATFORM = "#808080";

const PLATFORM_NAME = /^[a-z0-9_]+$/;

/**
 * The first of `color`, then `color` mixed toward `target` in 1 % steps, that
 * reaches `minimum` against every one of `grounds`.
 */
export function fitAll(color: string, grounds: readonly string[], target: string, minimum: number): string {
  for (let step = 0; step <= 100; step++) {
    const candidate = mix(color, target, step / 100);
    if (grounds.every((g) => contrast(candidate, g) >= minimum)) {
      return candidate;
    }
  }
  return target;
}

/** Text on a fill of `color`: the light scheme's ink or white, whichever contrasts more. */
export function textOn(color: string): string {
  const ink = schemeGrounds(color, "light").ink;
  return contrast(ink, color) >= contrast(WHITE, color) ? ink : WHITE;
}

/** Ground, card surface, lines and ink of a scheme, tinted toward the pack colour. */
export function schemeGrounds(
  idol: string,
  scheme: Scheme,
): { bg: string; surface: string; line: string; ink: string } {
  const base = BASES[scheme];
  const tint = TINT[scheme];
  return {
    bg: mix(base.ground, idol, tint.bg),
    surface: mix(base.ground, idol, tint.surface),
    line: mix(base.ground, idol, tint.line),
    ink: mix(base.ink, idol, tint.ink),
  };
}

export interface SchemeColors {
  bg: string;
  surface: string;
  line: string;
  ink: string;
  /** Secondary text. */
  muted: string;
  /** The pack colour as a fill, shifted only if no text colour reads on it. */
  idol: string;
  onIdol: string;
  /** Idol-coloured text and links. */
  idolText: string;
  /** Idol-coloured bars and borders. */
  idolMark: string;
  coverFrom: string;
  coverTo: string;
  onCover: string;
  flake: string;
  /** Text-legible colour per known platform. */
  sources: Record<string, string>;
  unknownSource: string;
  /** Error text. */
  danger: string;
  /** Control ground: chips, icon buttons, the selected segment. */
  tint: string;
  /** Control borders. */
  lineAccent: string;
}

/**
 * Every colour of one scheme. Text passes MIN_TEXT on both bg and surface; ink
 * needs no fitting (a few per cent of tint on near-black or near-white).
 */
export function schemeColors(
  idol: string,
  scheme: Scheme,
  platforms: Record<string, string> = PLATFORM_COLORS,
): SchemeColors {
  const { bg, surface, line, ink } = schemeGrounds(idol, scheme);
  const tint = mix(bg, idol, TINT_FILL[scheme]);
  const away = BASES[scheme].away;
  // UI text can sit on a control's tint; source colours never do (tags and
  // headings on bg and surface), so the sketch's teal and navy stay as decided.
  const text = (color: string) => fitAll(color, [bg, surface, tint], away, MIN_TEXT);
  const sourceText = (color: string) => fitAll(color, [bg, surface], away, MIN_TEXT);

  const onIdol = textOn(idol);
  const fill = fitAll(idol, [onIdol], onIdol === WHITE ? BLACK : WHITE, MIN_TEXT);

  let coverFrom: string;
  let coverTo: string;
  let onCover: string;
  if (scheme === "light") {
    // the pack colour, deepening toward black as far as the text allows
    onCover = textOn(idol);
    const awayFromText = onCover === WHITE ? BLACK : WHITE;
    coverFrom = fitAll(idol, [onCover], awayFromText, MIN_COVER);
    coverTo = coverFrom;
    for (let step = 1; step <= COVER_DEEPEN * 100; step++) {
      const candidate = mix(coverFrom, BLACK, step / 100);
      if (contrast(onCover, candidate) < MIN_COVER) {
        break;
      }
      coverTo = candidate;
    }
  } else {
    // the pack colour sunk toward the ground until light ink reads on it
    onCover = ink;
    coverFrom = fitAll(idol, [onCover], bg, MIN_COVER);
    coverTo = mix(coverFrom, bg, COVER_FADE);
  }

  // white flakes on the light cover, pack-coloured ones on the dark; the cover
  // text colour when the preferred one would vanish into the cover
  const preferred = scheme === "light" ? WHITE : idol;
  const flake = [coverFrom, coverTo].every((end) => contrast(preferred, end) >= MIN_FLAKE)
    ? preferred
    : onCover;

  // the pack colour where it shows on bg and surface, then faded toward the
  // ground for as long as it still does
  const pages = [bg, surface];
  const showsOnPages = (c: string) => pages.every((g) => contrast(c, g) >= MIN_LINE);
  const lineStart = fitAll(idol, pages, away, MIN_LINE);
  let lineAccent = lineStart;
  for (let step = 1; step <= 100; step++) {
    const candidate = mix(lineStart, bg, step / 100);
    if (!showsOnPages(candidate)) {
      break;
    }
    lineAccent = candidate;
  }

  const sources: Record<string, string> = {};
  for (const [platform, color] of Object.entries(platforms)) {
    sources[platform] = sourceText(color);
  }

  return {
    bg,
    surface,
    line,
    ink,
    muted: text(mix(ink, bg, 0.5)),
    idol: fill,
    onIdol,
    idolText: text(idol),
    idolMark: fitAll(idol, [bg, surface, tint], away, MIN_MARK),
    coverFrom,
    coverTo,
    onCover,
    flake,
    sources,
    unknownSource: text(UNKNOWN_PLATFORM),
    danger: text(ERROR_COLOR),
    tint,
    lineAccent,
  };
}

/** The CSS custom properties of one scheme, by name. */
export function schemeVariables(
  idol: string,
  scheme: Scheme,
  platforms: Record<string, string> = PLATFORM_COLORS,
): Record<string, string> {
  const c = schemeColors(idol, scheme, platforms);
  const vars: Record<string, string> = {
    "--bg": c.bg,
    "--surface": c.surface,
    "--line": c.line,
    "--ink": c.ink,
    "--muted": c.muted,
    "--idol": c.idol,
    "--on-idol": c.onIdol,
    "--idol-text": c.idolText,
    "--idol-mark": c.idolMark,
    "--cover-from": c.coverFrom,
    "--cover-to": c.coverTo,
    "--on-cover": c.onCover,
    "--flake": c.flake,
    "--src-unknown": c.unknownSource,
    "--danger": c.danger,
    "--tint": c.tint,
    "--line-accent": c.lineAccent,
  };
  for (const [platform, color] of Object.entries(c.sources)) {
    if (!PLATFORM_NAME.test(platform) || platform === "unknown") {
      throw new Error(`platform name not usable in a CSS variable: ${platform}`);
    }
    vars[`--src-${platform}`] = color;
  }
  return vars;
}

/** The <style> text: one rule per scheme, keyed by the boot script's data-scheme. */
export function themeCss(idol: string, platforms: Record<string, string> = PLATFORM_COLORS): string {
  return SCHEME_NAMES.map((scheme) => {
    const body = Object.entries(schemeVariables(idol, scheme, platforms))
      .map(([name, value]) => `${name}:${value};`)
      .join("");
    return `:root[data-scheme="${scheme}"]{color-scheme:${scheme};${body}}`;
  }).join("\n");
}

/** A CSS value for a platform's colour; an unknown or odd name falls back to grey. */
export function sourceColor(platform: string): string {
  return PLATFORM_NAME.test(platform)
    ? `var(--src-${platform}, var(--src-unknown))`
    : "var(--src-unknown)";
}
