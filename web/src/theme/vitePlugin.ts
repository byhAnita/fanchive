// Writes the theme colours into index.html at dev and build time (DESIGN 9.2
// "7b colour pass"): one <style> block derived from pack.json by palette.ts, so
// the first paint already has the right colours and nothing duplicates them.
// This file, palette.ts and contrast.ts are loaded by vite.config.ts, so their
// imports carry file extensions and a JSON import attribute, as Node's own
// module loader needs (Vite's planned native config loader).
import type { HtmlTagDescriptor, Plugin } from "vite";
import pack from "../generated/pack.json" with { type: "json" };
import { themeCss } from "./palette.ts";

export function themeTags(color: string): HtmlTagDescriptor[] {
  return [{ tag: "style", attrs: { "data-theme": true }, children: themeCss(color), injectTo: "head" }];
}

export function themePlugin(color: string = pack.theme.color): Plugin {
  return {
    name: "fanchive-theme",
    transformIndexHtml: () => themeTags(color),
  };
}
