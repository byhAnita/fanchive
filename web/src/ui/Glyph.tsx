// The emoji vocabulary (DESIGN 9.3): one glyph per concept, the same on every
// screen. The glyphs live in glyphs.json so the source stays ASCII; each is
// drawn aria-hidden, so a control's accessible name is its words only.
import glyphs from "./glyphs.json";
import ui from "./controls.module.css";

export type GlyphName = keyof typeof glyphs;

export const GLYPHS: Record<GlyphName, string> = glyphs;

export function Glyph({ name }: { name: GlyphName }) {
  return (
    <span className={ui.glyph} aria-hidden="true">
      {GLYPHS[name]}
    </span>
  );
}
