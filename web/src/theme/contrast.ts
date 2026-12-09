// WCAG 2 contrast ratio between two sRGB colours, written as #RRGGBB.
// https://www.w3.org/TR/WCAG22/#dfn-contrast-ratio

export type Rgb = readonly [number, number, number];

const HEX = /^#[0-9a-f]{6}$/i;

export function parseHex(hex: string): Rgb {
  if (!HEX.test(hex)) {
    throw new Error(`not a #RRGGBB colour: ${hex}`);
  }
  return [
    parseInt(hex.slice(1, 3), 16),
    parseInt(hex.slice(3, 5), 16),
    parseInt(hex.slice(5, 7), 16),
  ];
}

export function toHex(rgb: Rgb): string {
  return "#" + rgb.map((c) => c.toString(16).padStart(2, "0").toUpperCase()).join("");
}

function linear(channel: number): number {
  const c = channel / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

export function luminance(hex: string): number {
  const [r, g, b] = parseHex(hex);
  return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
}

export function contrast(a: string, b: string): number {
  const la = luminance(a);
  const lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

/** `color` moved a fraction `k` (0..1) of the way toward `target`, per channel. */
export function mix(color: string, target: string, k: number): string {
  const a = parseHex(color);
  const b = parseHex(target);
  const channel = (i: 0 | 1 | 2) => Math.round(a[i] + (b[i] - a[i]) * k);
  return toHex([channel(0), channel(1), channel(2)]);
}

/**
 * The first of `color`, then `color` mixed toward `target` in 1 % steps, that
 * reaches `minimum` contrast against `background`. `target` itself is the last
 * step, so black or white always ends the search.
 */
export function fitContrast(
  color: string,
  background: string,
  target: string,
  minimum: number,
): string {
  for (let step = 0; step <= 100; step++) {
    const candidate = mix(color, target, step / 100);
    if (contrast(candidate, background) >= minimum) {
      return candidate;
    }
  }
  return target;
}
