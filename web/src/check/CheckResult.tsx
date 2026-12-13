// A check's answer (DESIGN 10.1, 3-4 details, "Result"): the verdict band with
// its fixed sub-line, the reason, the quotes that passed the citation check, the
// notes, the posts the model read, and the usage line.
import { Link } from "react-router";
import type { Citation, RetrievedDoc, Verdict, VerifyResponse } from "../api/agent";
import type { SourceOut } from "../api/client";
import { useLang, useT } from "../display/DisplayContext";
import { shanghaiDate } from "../search/dates";
import { sourceName } from "../search/filters";
import { sourceColor } from "../theme/palette";
import { Glyph } from "../ui/Glyph";
import ui from "../ui/controls.module.css";
import { UNKNOWN, formatCost, seconds } from "./cost";
import styles from "./Check.module.css";

/** Where a quoted post links back to: this page. */
export const CHECK_PATH = "/check";

const BAND: Record<Verdict, string> = {
  supported: styles.supported!,
  contradicted: styles.contradicted!,
  not_enough_evidence: styles.noEvidence!,
};

function VerdictGlyph({ verdict }: { verdict: Verdict }) {
  if (verdict === "supported") {
    return <Glyph name="supported" />;
  }
  if (verdict === "contradicted") {
    return <Glyph name="contradicted" />;
  }
  return <Glyph name="noEvidence" />;
}

function sourceStyle(sources: readonly SourceOut[] | null, key: string): Record<string, string> {
  const platform = sources?.find((s) => s.source_key === key)?.platform ?? "";
  return { "--src": sourceColor(platform) };
}

/** Date and source, as on a search card. Quotes carry no precision: the day is shown. */
function Meta({ doc, sources }: { doc: Citation | RetrievedDoc; sources: readonly SourceOut[] | null }) {
  const t = useT();
  const lang = useLang();
  return (
    <span className={styles.meta}>
      <span className={styles.dot} aria-hidden="true" />
      <span>{sourceName(sources, doc.source_key, lang)}</span>
      <span aria-hidden="true">{"\u00b7"}</span>
      <span>{shanghaiDate(doc.published_at, "day") ?? t("date.unknown")}</span>
    </span>
  );
}

function count(value: number | null | undefined): string {
  return value === null || value === undefined ? UNKNOWN : String(value);
}

interface Props {
  result: VerifyResponse;
  sources: readonly SourceOut[] | null;
}

export function CheckResult({ result, sources }: Props) {
  const t = useT();
  const { usage } = result;
  const cost = formatCost(usage.cost_usd);
  return (
    <section className={styles.result} aria-live="polite">
      <div className={`${styles.band} ${BAND[result.verdict]}`}>
        <h2>
          <VerdictGlyph verdict={result.verdict} />
          <span>{t(`check.verdict.${result.verdict}`)}</span>
        </h2>
        <p>{t("check.verdict.note")}</p>
      </div>

      {result.reason !== "" && (
        <div className={styles.block}>
          <h3>{t("check.reason")}</h3>
          <p className={styles.reason}>{result.reason}</p>
        </div>
      )}

      {result.downgraded && <p className={styles.note}>{t("check.downgraded")}</p>}
      {result.dropped_quotes > 0 && (
        <p className={styles.note}>{t("check.dropped", { n: result.dropped_quotes })}</p>
      )}

      {result.quotes.length > 0 && (
        <div className={styles.block}>
          <h3>{t("check.quotes")}</h3>
          <ul className={styles.quotes}>
            {result.quotes.map((quote, index) => (
              <li key={index}>
                <Link
                  to={`/d/${quote.document_id}`}
                  state={{ from: CHECK_PATH }}
                  className={styles.quote}
                  style={sourceStyle(sources, quote.source_key)}
                >
                  <Meta doc={quote} sources={sources} />
                  <q>{quote.text}</q>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      {result.retrieved.length > 0 && (
        <details className={`${ui.card} ${styles.retrieved}`}>
          <summary>{t("check.retrieved", { n: result.retrieved.length })}</summary>
          <ul>
            {result.retrieved.map((doc) => (
              <li key={doc.document_id}>
                <Link
                  to={`/d/${doc.document_id}`}
                  state={{ from: CHECK_PATH }}
                  style={sourceStyle(sources, doc.source_key)}
                >
                  <Meta doc={doc} sources={sources} />
                  {doc.title && <strong className={styles.docTitle}>{doc.title}</strong>}
                  {doc.preview !== "" && <span className={styles.preview}>{doc.preview}</span>}
                  {!doc.title && doc.preview === "" && (
                    <span className={styles.preview}>{t("card.noText")}</span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        </details>
      )}

      {result.context === "all" && (
        <p className={styles.readAll}>{t("check.readAll", { n: result.given })}</p>
      )}

      <p className={styles.usage}>
        <span>{usage.reported_model ?? usage.model}</span>
        <span>
          {t("check.usage.tokens", { input: count(usage.input_tokens), output: count(usage.output_tokens) })}
        </span>
        <span>{t("check.usage.time", { s: seconds(usage.total_ms) })}</span>
        <span>
          {cost === null ? t("check.usage.costUnknown", { cost: UNKNOWN }) : t("check.usage.cost", { cost })}
        </span>
        {result.attempts !== 1 && <span>{t("check.usage.attempts", { n: result.attempts })}</span>}
      </p>
    </section>
  );
}
