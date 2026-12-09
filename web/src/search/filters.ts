// Which filters the sheet shows (DESIGN 9.1 item 5): a list filter appears only
// when /api/sources gives it two or more values. Derived, never a fixed list.
import type { SourceOut } from "../api/client";

export interface Choice {
  value: string;
  documents: number;
}

export interface FilterChoices {
  source: Choice[];
  platform: Choice[];
  role: Choice[];
  /** Years with documents, oldest first. */
  years: number[];
}

function tally(sources: readonly SourceOut[], pick: (s: SourceOut) => string): Choice[] {
  const counts = new Map<string, number>();
  for (const source of sources) {
    counts.set(pick(source), (counts.get(pick(source)) ?? 0) + source.documents);
  }
  const choices = [...counts.entries()].map(([value, documents]) => ({ value, documents }));
  return choices.length >= 2 ? choices : [];
}

/** Choices are listed oldest source first, as About lists them (DESIGN 1: early years first). */
export function filterChoices(unordered: readonly SourceOut[]): FilterChoices {
  const sources = [...unordered].sort((a, b) => (a.first ?? "9999").localeCompare(b.first ?? "9999"));
  const years = new Set<number>();
  for (const source of sources) {
    for (const { year, documents } of source.years) {
      if (documents > 0) {
        years.add(year);
      }
    }
  }
  const source = tally(sources, (s) => s.source_key);
  // A filter that splits the sources exactly as the source filter does (one
  // source per value) repeats it: hidden. Platform in the demo is that case.
  const unlessSame = (choices: Choice[]) => (choices.length < sources.length ? choices : []);
  return {
    source,
    platform: unlessSame(tally(sources, (s) => s.platform)),
    role: unlessSame(tally(sources, (s) => s.role)),
    years: [...years].sort((a, b) => a - b),
  };
}

/** The source's display name: its name in the UI language, else zh, else its key. */
export function sourceName(
  sources: readonly SourceOut[] | null,
  key: string,
  lang: string,
): string {
  const source = sources?.find((s) => s.source_key === key);
  return source?.name[lang] ?? source?.name.zh ?? key;
}

/** Links from the data are drawn only for http(s); anything else gets no link. */
export function safeHref(url: string | null | undefined): string | null {
  if (!url) {
    return null;
  }
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.href : null;
  } catch {
    return null;
  }
}
