// The app icon as SVG text, derived from the pack colour (DESIGN 9.2 7d): the
// light cover's gradient with its flake colour, the snowflake inside the
// maskable safe circle. scripts/render_icons.py renders it to the PNGs in
// public/icons/; icon.test.ts fails when they are stale.
// Loaded by vite.config.ts through Node's module loader: imports carry extensions.
import { SNOWFLAKE_ARM_PATHS, SNOWFLAKE_ARMS, SNOWFLAKE_RADIUS, SNOWFLAKE_STROKE } from "../icons/snowflake.ts";
import { schemeColors } from "../theme/palette.ts";

export const ICON_SIZE = 512;
/** The glyph's reach as a share of the icon width; the maskable safe circle is 0.4. */
export const GLYPH_REACH = 0.3;

export function iconSvg(color: string, icon: string): string {
  if (icon !== "snowflake") {
    throw new Error(`no app icon drawing for theme.icon "${icon}"`);
  }
  const c = schemeColors(color, "light");
  const half = ICON_SIZE / 2;
  const scale = (GLYPH_REACH * ICON_SIZE) / SNOWFLAKE_RADIUS;
  const arms = SNOWFLAKE_ARMS.map(
    (angle) => `<g transform="rotate(${angle})">${SNOWFLAKE_ARM_PATHS.map((d) => `<path d="${d}"/>`).join("")}</g>`,
  ).join("");
  return [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${ICON_SIZE} ${ICON_SIZE}" width="${ICON_SIZE}" height="${ICON_SIZE}">`,
    `<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">`,
    `<stop offset="0" stop-color="${c.coverFrom}"/><stop offset="1" stop-color="${c.coverTo}"/>`,
    `</linearGradient></defs>`,
    `<rect width="${ICON_SIZE}" height="${ICON_SIZE}" fill="url(#g)"/>`,
    `<g transform="translate(${half} ${half}) scale(${scale.toFixed(4)})" fill="none" stroke="${c.flake}" stroke-width="${SNOWFLAKE_STROKE}" stroke-linecap="round">`,
    arms,
    `</g></svg>`,
    "",
  ].join("\n");
}
