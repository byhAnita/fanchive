// The cover on top of Home (DESIGN 9.1 second round, 9.3): idol colour band,
// snowflake pattern, the `title` facts as the heading and the `cover` facts
// under it as pills, each with its pack emoji. Facts are chosen by `shown_on`,
// never by key.
import { useLang, useT } from "../display/DisplayContext";
import { iconFor } from "../icons";
import { factValue, factsShownOn, sourceOf } from "../pack";
import type { ProfileSource, WebPack } from "../pack";
import styles from "./Cover.module.css";

const PATTERN = [
  { top: "8%", left: "72%", size: "4.5rem" },
  { top: "52%", left: "86%", size: "2.5rem" },
  { top: "64%", left: "58%", size: "1.75rem" },
  { top: "14%", left: "92%", size: "1.5rem" },
];

export function Cover({ pack }: { pack: WebPack }) {
  const lang = useLang();
  const t = useT();
  const Icon = iconFor(pack.theme.icon);
  const title = factsShownOn(pack, "title");
  const facts = factsShownOn(pack, "cover");
  const sources: ProfileSource[] = [];
  for (const fact of [...title, ...facts]) {
    const source = sourceOf(pack, fact);
    if (!sources.includes(source)) {
      sources.push(source);
    }
  }
  return (
    <section className={styles.cover}>
      {Icon &&
        PATTERN.map((p, i) => (
          <Icon
            key={i}
            className={styles.flake}
            style={{ top: p.top, left: p.left, width: p.size, height: p.size }}
          />
        ))}
      <h1 className={styles.title}>
        {title.map((fact) => (
          <span key={fact.key}>{factValue(fact, lang)}</span>
        ))}
      </h1>
      <dl className={styles.facts}>
        {facts.map((fact) => (
          <div key={fact.key} className={styles.fact}>
            <dt>
              {fact.emoji !== null && (
                <span className={styles.emoji} aria-hidden="true">
                  {fact.emoji}
                </span>
              )}
              {fact.label[lang]}
            </dt>
            <dd>{factValue(fact, lang)}</dd>
          </div>
        ))}
      </dl>
      <p className={styles.source}>
        {t("cover.sourceLabel")}
        {sources.map((s, i) => (
          <span key={s.id}>
            {i > 0 && t("list.separator")}
            <a href={s.url} target="_blank" rel="noreferrer">
              {s.name[lang]}
            </a>
          </span>
        ))}
      </p>
    </section>
  );
}
