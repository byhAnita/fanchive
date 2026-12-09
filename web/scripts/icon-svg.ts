// Prints the app icon SVG for pack.json to stdout (DESIGN 9.2 7d).
// ../scripts/render_icons.py runs this and writes public/icons/icon.svg;
// `npm run icons` runs that. iconSvg() ends with one newline, console.log adds it back.
import pack from "../src/generated/pack.json" with { type: "json" };
import { iconSvg } from "../src/pwa/icon.ts";

console.log(iconSvg(pack.theme.color, pack.theme.icon).trimEnd());
