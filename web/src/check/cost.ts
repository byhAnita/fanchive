// Numbers on the check page. Every one is labelled for what it is: a cost is an
// estimate from the price table, a ratio is a calculation, an unknown is a dash.
import type { ModelOut } from "../api/agent";

export const UNKNOWN = String.fromCharCode(0x2014);

/** The API's claim limit, in code points as Python counts them. */
export const CLAIM_MAX = 300;

/** Code points, not UTF-16 units: the limit the API applies. */
export function codePoints(text: string): number {
  return [...text].length;
}

/** A typical check: the medians of the 2026-12-12 live run (docs/PERFORMANCE.md). */
export const TYPICAL_INPUT_TOKENS = 1000;
export const TYPICAL_OUTPUT_TOKENS = 70;

function typicalCost(model: ModelOut): number {
  return (
    (TYPICAL_INPUT_TOKENS * model.input_per_million + TYPICAL_OUTPUT_TOKENS * model.output_per_million) /
    1_000_000
  );
}

/** How many times the default model's cost a typical check on `model` is, rounded; null if unknown. */
export function costRatio(model: ModelOut, reference: ModelOut): number | null {
  const base = typicalCost(reference);
  if (!(base > 0)) {
    return null;
  }
  return Math.round(typicalCost(model) / base);
}

/** "$0.00017" (two significant digits), or null for an unknown cost. */
export function formatCost(usd: number | null | undefined): string | null {
  if (usd === null || usd === undefined || !Number.isFinite(usd) || usd < 0) {
    return null;
  }
  if (usd === 0) {
    return "$0";
  }
  if (usd < 0.000001) {
    return "< $0.000001";
  }
  return `$${usd.toPrecision(2)}`;
}

/** Milliseconds as seconds with one decimal, "1.1". */
export function seconds(ms: number): string {
  return (ms / 1000).toFixed(1);
}
