// The last check of this tab, so opening a quoted post and coming back does not
// lose a result the visitor paid for. Memory only: gone on reload, never stored.
import type { VerifyResponse } from "../api/agent";

export interface LastCheck {
  claim: string;
  result: VerifyResponse;
}

let last: LastCheck | null = null;

export function lastCheck(): LastCheck | null {
  return last;
}

export function keepCheck(check: LastCheck | null): void {
  last = check;
}

/** One check of this tab, for the usage block in the key panel. Unknown = null. */
export interface UsageEntry {
  at: number; // Date.now() when the answer (or the failure) came
  model: string;
  ok: boolean;
  calls: number | null; // provider calls made; null when no answer came at all
  totalMs: number | null;
  inputTokens: number | null;
  cachedTokens: number | null;
  costUsd: number | null;
}

let usage: UsageEntry[] = [];

export function usageLog(): readonly UsageEntry[] {
  return usage;
}

export function recordUsage(entry: UsageEntry): void {
  usage = [...usage, entry];
}

/** Tests only: a fresh tab. */
export function clearUsage(): void {
  usage = [];
}

export interface UsageSummary {
  checks: number;
  calls: number | null; // null when no entry knows its calls
  averageMs: number | null;
  cacheRate: number | null; // 0..1
  costUsd: number | null; // the sum of the known costs
  unknownCosts: number;
}

function known(values: (number | null)[]): number[] {
  return values.filter((v): v is number => v !== null && Number.isFinite(v));
}

function sumOrNull(values: (number | null)[]): number | null {
  const found = known(values);
  return found.length === 0 ? null : found.reduce((a, b) => a + b, 0);
}

export function summarize(entries: readonly UsageEntry[]): UsageSummary {
  const times = known(entries.map((e) => e.totalMs));
  const withTokens = entries.filter((e) => e.inputTokens !== null && e.cachedTokens !== null);
  const input = withTokens.reduce((a, e) => a + (e.inputTokens ?? 0), 0);
  const cached = withTokens.reduce((a, e) => a + (e.cachedTokens ?? 0), 0);
  return {
    checks: entries.length,
    calls: sumOrNull(entries.map((e) => e.calls)),
    averageMs: times.length === 0 ? null : times.reduce((a, b) => a + b, 0) / times.length,
    cacheRate: input > 0 ? cached / input : null,
    costUsd: sumOrNull(entries.map((e) => e.costUsd)),
    unknownCosts: entries.filter((e) => e.costUsd === null).length,
  };
}
