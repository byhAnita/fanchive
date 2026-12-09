// The idol pack's display part, exported by `fanchive export-web` (DESIGN 9.2 7a)
// and checked here once at startup: a malformed file fails loudly, not as a
// half-drawn cover.
import raw from "./generated/pack.json";
import type { Lang } from "./display/settings";

export type ShownOn = "title" | "cover" | "about";
const SHOWN_ON: readonly ShownOn[] = ["title", "cover", "about"];

export interface Bilingual {
  zh: string;
  en: string;
}

export interface ProfileSource {
  id: string;
  name: Bilingual;
  tag: Bilingual;
  url: string;
}

export interface Fact {
  key: string;
  label: Bilingual;
  value: { zh: string; en: string | null };
  source: string;
  ref: string | null;
  shown_on: ShownOn;
  /** Shown before the label on the cover and in About (DESIGN 9.3). */
  emoji: string | null;
}

export interface WebPack {
  pack: string;
  display_name: Bilingual;
  theme: { color: string; color_source: string; icon: string };
  profile: { sources: ProfileSource[]; facts: Fact[] };
}

type RawPack = typeof raw;

export function checkPack(input: RawPack): WebPack {
  const facts = input.profile.facts.map((fact) => {
    const shownOn = SHOWN_ON.find((s) => s === fact.shown_on);
    if (shownOn === undefined) {
      throw new Error(`pack fact ${fact.key}: unknown shown_on ${fact.shown_on}`);
    }
    return { ...fact, shown_on: shownOn };
  });
  const ids = new Set(input.profile.sources.map((s) => s.id));
  for (const fact of facts) {
    if (!ids.has(fact.source)) {
      throw new Error(`pack fact ${fact.key}: unknown source ${fact.source}`);
    }
  }
  return { ...input, profile: { sources: input.profile.sources, facts } };
}

export const PACK: WebPack = checkPack(raw);

export function factsShownOn(pack: WebPack, where: ShownOn): Fact[] {
  return pack.profile.facts.filter((f) => f.shown_on === where);
}

export function sourceOf(pack: WebPack, fact: Fact): ProfileSource {
  const source = pack.profile.sources.find((s) => s.id === fact.source);
  if (source === undefined) {
    throw new Error(`pack fact ${fact.key}: unknown source ${fact.source}`);
  }
  return source;
}

/** A pack value in the UI language; zh where the pack gives no English (DESIGN 9.2 7a). */
export function factValue(fact: Fact, lang: Lang): string {
  return lang === "en" ? (fact.value.en ?? fact.value.zh) : fact.value.zh;
}
