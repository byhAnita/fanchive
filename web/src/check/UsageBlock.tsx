// Session usage in the key panel (DESIGN 10.1, "Session usage in the key panel"):
// totals for this tab and one line per check in a box that scrolls. An unknown
// figure is a dash, never 0; the cost total says how many costs it is missing.
import type { ProviderOut } from "../api/agent";
import { useLang, useT } from "../display/DisplayContext";
import { Glyph } from "../ui/Glyph";
import { UNKNOWN, formatCost, seconds } from "./cost";
import { summarize } from "./session";
import type { UsageEntry } from "./session";
import styles from "./KeyPanel.module.css";

interface Props {
  provider: ProviderOut;
  entries: readonly UsageEntry[];
  headingId: string;
}

function percent(rate: number | null): string {
  return rate === null ? UNKNOWN : `${Math.round(rate * 100)}%`;
}

function entryRate(entry: UsageEntry): number | null {
  return entry.inputTokens !== null && entry.cachedTokens !== null && entry.inputTokens > 0
    ? entry.cachedTokens / entry.inputTokens
    : null;
}

export function UsageBlock({ provider, entries, headingId }: Props) {
  const t = useT();
  const lang = useLang();
  const sum = summarize(entries);
  const clock = new Intl.DateTimeFormat(lang === "zh" ? "zh-CN" : "en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  });
  const total = formatCost(sum.costUsd) ?? UNKNOWN;

  return (
    <section className={styles.usage} aria-labelledby={headingId}>
      <h3 id={headingId}>
        <Glyph name="usage" />
        <span>{t("check.usage.title")}</span>
      </h3>
      <dl className={styles.stats}>
        <div>
          <dt>{t("check.usage.checks")}</dt>
          <dd>
            {sum.checks}
            {sum.calls !== null && sum.calls !== sum.checks && (
              <small>{t("check.usage.attempts", { n: sum.calls })}</small>
            )}
          </dd>
        </div>
        <div>
          <dt>{t("check.usage.average")}</dt>
          <dd>{sum.averageMs === null ? UNKNOWN : t("check.usage.time", { s: seconds(sum.averageMs) })}</dd>
        </div>
        <div>
          <dt>{t("check.usage.cache")}</dt>
          <dd>{percent(sum.cacheRate)}</dd>
        </div>
        <div>
          <dt>{t("check.usage.total")}</dt>
          <dd>{total}</dd>
        </div>
      </dl>
      {sum.unknownCosts > 0 && <p className={styles.muted}>{t("check.usage.unknownCosts", { n: sum.unknownCosts })}</p>}
      {entries.length === 0 ? (
        <p className={styles.muted}>{t("check.usage.empty")}</p>
      ) : (
        // A scrolling region must take focus, so a keyboard can scroll it.
        <ol className={styles.usageList} tabIndex={0} aria-label={t("check.usage.list")}>
          {[...entries].reverse().map((entry, i) => (
            <li key={`${entry.at}-${i}`}>
              <span>{clock.format(entry.at)}</span>
              <span>{entry.model}</span>
              {entry.ok ? (
                <>
                  <span>{entry.totalMs === null ? UNKNOWN : t("check.usage.time", { s: seconds(entry.totalMs) })}</span>
                  <span>{t("check.usage.rowCache", { p: percent(entryRate(entry)) })}</span>
                </>
              ) : (
                <span className={styles.failed}>{t("check.usage.failed")}</span>
              )}
              <span>{formatCost(entry.costUsd) ?? UNKNOWN}</span>
            </li>
          ))}
        </ol>
      )}
      <p className={styles.muted}>{t("check.usage.foot", { provider: provider.display_name })}</p>
    </section>
  );
}
