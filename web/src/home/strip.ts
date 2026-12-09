// The home page's year strip (DESIGN 9.1 second round, 9.2 7b): one button per
// year with posts, and one break for each run of years without any.
import type { SourceOut } from "../api/client";
import { EMPTY_QUERY, searchHref } from "../search/url";

export type StripItem =
  | { kind: "year"; year: number; count: number }
  | { kind: "gap"; from: number; to: number };

/** Documents per year, summed over every source. */
export function perYear(sources: readonly SourceOut[]): Map<number, number> {
  const counts = new Map<number, number>();
  for (const source of sources) {
    for (const { year, documents } of source.years) {
      counts.set(year, (counts.get(year) ?? 0) + documents);
    }
  }
  return counts;
}

/** Years from the first with posts to the last, empty runs merged into gaps. */
export function buildStrip(counts: ReadonlyMap<number, number>): StripItem[] {
  const years = [...counts.entries()].filter(([, n]) => n > 0).map(([y]) => y);
  if (years.length === 0) {
    return [];
  }
  const first = Math.min(...years);
  const last = Math.max(...years);
  const items: StripItem[] = [];
  for (let year = first; year <= last; year++) {
    const count = counts.get(year) ?? 0;
    if (count > 0) {
      items.push({ kind: "year", year, count });
      continue;
    }
    const previous = items[items.length - 1];
    if (previous?.kind === "gap") {
      previous.to = year;
    } else {
      items.push({ kind: "gap", from: year, to: year });
    }
  }
  return items;
}

/** The search URL for one year, oldest first (DESIGN 9.1: no API change). */
export function yearHref(year: number): string {
  return searchHref({ ...EMPTY_QUERY, from: year, to: year, sort: "oldest" });
}

export const FROM_START_HREF = searchHref({ ...EMPTY_QUERY, sort: "oldest" });
