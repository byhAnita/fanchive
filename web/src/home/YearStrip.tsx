import { useEffect, useRef } from "react";
import { Link } from "react-router";
import type { Loaded, SourceOut } from "../api/client";
import { useT } from "../display/DisplayContext";
import { buildStrip, perYear, yearHref } from "./strip";
import styles from "./YearStrip.module.css";

interface Props {
  sources: Loaded<SourceOut[]>;
  /** The year being shown (the results page): marked and scrolled into view. */
  current?: number | null;
}

export function YearStrip({ sources, current = null }: Props) {
  const t = useT();
  const marked = useRef<HTMLAnchorElement>(null);
  const ready = sources.status === "ok";
  useEffect(() => {
    // jsdom has no scrollIntoView
    marked.current?.scrollIntoView?.({ inline: "center", block: "nearest" });
  }, [current, ready]);
  if (sources.status === "loading") {
    return <p className={styles.note}>{t("strip.loading")}</p>;
  }
  if (sources.status === "error") {
    return <p className={styles.note}>{t("strip.error")}</p>;
  }
  const items = buildStrip(perYear(sources.data));
  if (items.length === 0) {
    return <p className={styles.note}>{t("strip.empty")}</p>;
  }
  const max = Math.max(...items.map((i) => (i.kind === "year" ? i.count : 0)));
  return (
    <nav aria-label={t("strip.title")}>
      <ol className={styles.strip}>
        {items.map((item) =>
          item.kind === "year" ? (
            <li key={item.year}>
              <Link
                className={styles.year}
                to={yearHref(item.year)}
                ref={item.year === current ? marked : undefined}
                aria-current={item.year === current ? "page" : undefined}
                aria-label={t("strip.year", { year: item.year, n: item.count })}
              >
                <span className={styles.count}>{t("strip.count", { n: item.count })}</span>
                <span className={styles.track}>
                  <span
                    className={styles.bar}
                    style={{ height: `${Math.max(8, (100 * item.count) / max)}%` }}
                  />
                </span>
                <span className={styles.label}>{item.year}</span>
              </Link>
            </li>
          ) : (
            <li key={`gap-${item.from}`} className={styles.gap}>
              {item.from === item.to
                ? t("strip.gapOne", { year: item.from })
                : t("strip.gap", { from: item.from, to: item.to })}
            </li>
          ),
        )}
      </ol>
    </nav>
  );
}
