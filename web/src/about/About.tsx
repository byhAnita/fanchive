// About (DESIGN 9.1 second round, 9.2 7b): guide, profile facts with their
// sources, the archive's sources with per-year bars, privacy and takedown, contact.
import { Link } from "react-router";
import { useSources } from "../api/client";
import type { SourceOut } from "../api/client";
import { IS_STATIC } from "../api/mode";
import { useLang, useT } from "../display/DisplayContext";
import { yearHref } from "../home/strip";
import { factValue, sourceOf } from "../pack";
import type { WebPack } from "../pack";
import { sourceColor } from "../theme/palette";
import styles from "./About.module.css";

/** An unknown value shows as an em dash, never as 0 or blank. */
const UNKNOWN = String.fromCharCode(0x2014);

/** Contact: the public repo's issues, and Yuhan's email on her decision (DESIGN 9.2 7b). */
export const CONTACT_URL = "https://github.com/byhAnita/fanchive/issues";
export const CONTACT_EMAIL = "anitayh1119@gmail.com";

function Profile({ pack }: { pack: WebPack }) {
  const lang = useLang();
  const t = useT();
  return (
    <dl className={styles.facts}>
      {pack.profile.facts.map((fact) => {
        const source = sourceOf(pack, fact);
        return (
          <div key={fact.key} className={styles.fact}>
            <dt>
              {fact.emoji !== null && (
                <span className={styles.emoji} aria-hidden="true">
                  {fact.emoji}
                </span>
              )}
              {fact.label[lang]}
            </dt>
            <dd>
              {factValue(fact, lang)}{" "}
              <a className={styles.tag} href={source.url} target="_blank" rel="noreferrer">
                {source.tag[lang]}
              </a>
              {fact.ref !== null && (
                <>
                  {" "}
                  <a className={styles.ref} href={fact.ref} target="_blank" rel="noreferrer">
                    {t("about.profile.ref")}
                  </a>
                </>
              )}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

/** Earliest source first, as the archive is read (DESIGN 1: early years first). */
export function oldestFirst(sources: readonly SourceOut[]): SourceOut[] {
  const key = (s: SourceOut) => s.first ?? "9999";
  return [...sources].sort((a, b) => key(a).localeCompare(key(b)));
}

/** The source's colour as --src, read by the row's border, heading and bars. */
function sourceStyle(platform: string): Record<string, string> {
  return { "--src": sourceColor(platform) };
}

function SourceRow({ source }: { source: SourceOut }) {
  const lang = useLang();
  const t = useT();
  const max = Math.max(1, ...source.years.map((y) => y.documents));
  return (
    <li className={styles.source} style={sourceStyle(source.platform)}>
      <h3>{source.name[lang] ?? source.name.zh ?? source.source_key}</h3>
      <p>
        {t("about.sources.count", {
          n: source.documents,
          first: source.first ?? UNKNOWN,
          last: source.last ?? UNKNOWN,
        })}
      </p>
      <ol className={styles.bars}>
        {source.years.map((y) => (
          <li key={y.year}>
            <Link
              to={yearHref(y.year)}
              aria-label={t("strip.year", { year: y.year, n: y.documents })}
            >
              <span className={styles.barTrack}>
                <span
                  className={styles.bar}
                  style={{ height: `${Math.max(8, (100 * y.documents) / max)}%` }}
                />
              </span>
              <span className={styles.barYear}>{String(y.year).slice(2)}</span>
            </Link>
          </li>
        ))}
      </ol>
    </li>
  );
}

export function About({ pack }: { pack: WebPack }) {
  const lang = useLang();
  const t = useT();
  const sources = useSources();
  return (
    <article className={styles.about}>
      <h1>{t("about.title")}</h1>

      <section>
        <h2>{t("about.guide.title")}</h2>
        <p>{t("about.guide.p1", { name: pack.display_name[lang] })}</p>
        <p>{t("about.guide.p2")}</p>
        {IS_STATIC && <p>{t("error.searchLater.body")}</p>}
      </section>

      <section>
        <h2>{t("about.profile.title")}</h2>
        <Profile pack={pack} />
      </section>

      <section>
        <h2>{t("about.sources.title")}</h2>
        {sources.status === "loading" && <p>{t("strip.loading")}</p>}
        {sources.status === "error" && <p>{t("strip.error")}</p>}
        {sources.status === "ok" && (
          <ul className={styles.sources}>
            {oldestFirst(sources.data).map((s) => (
              <SourceRow key={s.source_key} source={s} />
            ))}
          </ul>
        )}
      </section>

      {!IS_STATIC && (
        <section>
          <h2>{t("about.check.title")}</h2>
          <p>{t("about.check.p1")}</p>
          <p>{t("about.check.p2")}</p>
          <p>{t("about.check.p3")}</p>
          <p>{t("about.check.p4")}</p>
          <p>
            <Link to="/check">{t("home.check")}</Link>
          </p>
        </section>
      )}

      <section>
        <h2>{t("about.privacy.title")}</h2>
        <p>{t("about.privacy.p1")}</p>
        <p>{t("about.privacy.p2")}</p>
      </section>

      <section>
        <h2>{t("about.contact.title")}</h2>
        <p>
          {t("about.contact.body")}{" "}
          <a href={CONTACT_URL} target="_blank" rel="noreferrer">
            {CONTACT_URL.replace("https://", "")}
          </a>
        </p>
        <p>
          {t("about.contact.email")}{" "}
          <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>
        </p>
      </section>
    </article>
  );
}
