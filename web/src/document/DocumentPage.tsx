// One post, /d/:id (DESIGN 9.1 sketch v1 screen 4, 9.2 7c): full text, the
// photo fallback box, the original link, earlier / later across both accounts.
import { Link, useLocation, useParams } from "react-router";
import { fetchDocument, useSources } from "../api/client";
import type { DocumentOut } from "../api/client";
import { describeError } from "../api/errors";
import { useLoad } from "../api/useLoad";
import { useOnline } from "../api/useOnline";
import { useLang, useT } from "../display/DisplayContext";
import type { MessageKey } from "../i18n/messages";
import { ErrorCard } from "../layout/ErrorCard";
import { shanghaiDate } from "../search/dates";
import { safeHref, sourceName } from "../search/filters";
import { sourceColor } from "../theme/palette";
import { Glyph } from "../ui/Glyph";
import ui from "../ui/controls.module.css";
import styles from "./DocumentPage.module.css";

/** Paragraphs at blank lines; single line breaks stay inside a paragraph. */
export function paragraphs(text: string): string[] {
  return text
    .split(/\n[ \t\u3000]*\n/u)
    .map((p) => p.replace(/^\n+|\n+$/gu, ""))
    .filter((p) => p.trim() !== "");
}

const ROLE: Record<DocumentOut["role"], MessageKey> = {
  idol: "role.idol",
  official: "role.official",
  fanclub: "role.fanclub",
  media: "role.media",
  fan: "role.fan",
  unknown: "role.unknown",
};

interface BackState {
  from?: unknown;
}

/** Where the back link goes: the results page or the check page this came from, if one of ours. */
export function backHref(state: unknown): string | null {
  const from = (state as BackState | null)?.from;
  return typeof from === "string" && (from.startsWith("/search") || from === "/check") ? from : null;
}

export function DocumentPage() {
  const { id = "" } = useParams();
  const location = useLocation();
  const t = useT();
  const { state, retry } = useLoad((signal) => fetchDocument(id, signal), id);
  const online = useOnline(retry);
  const back = backHref(location.state);

  return (
    <article className={styles.page}>
      <Link className={`${ui.secondary} ${styles.back}`} to={back ?? "/"}>
        <span aria-hidden="true">{"\u2039"}</span>
        {back === null ? t("doc.home") : back === "/check" ? t("doc.backCheck") : t("doc.back")}
      </Link>
      {state.status === "loading" && (
        <div className={`${ui.card} ${styles.skeleton}`} aria-busy="true" aria-label={t("results.loading")} />
      )}
      {state.status === "error" && (
        <ErrorCard problem={describeError(state.error, online, true)} onRetry={retry} />
      )}
      {state.status === "ok" && <DocumentBody doc={state.data} back={back} />}
    </article>
  );
}

function DocumentBody({ doc, back }: { doc: DocumentOut; back: string | null }) {
  const t = useT();
  const lang = useLang();
  const sourcesState = useSources();
  const sources = sourcesState.status === "ok" ? sourcesState.data : null;
  const source = sourceName(sources, doc.source_key, lang);
  const date = shanghaiDate(doc.published_at, doc.date_precision);
  const images = doc.media.filter((m) => m.type === "image").length;
  const videos = doc.media.filter((m) => m.type === "video").length;
  const original = safeHref(doc.url);
  const archive = safeHref(doc.archive_url);
  const keep = back ? { from: back } : undefined;

  return (
    <>
      <p className={styles.meta}>
        <span
          className={styles.tag}
          style={{ "--src": sourceColor(doc.platform) } as Record<string, string>}
        >
          {source}
        </span>
        <span>
          {doc.author_name ? `${doc.author_name} \u00b7 ` : ""}
          {t(ROLE[doc.role])}
        </span>
      </p>
      {doc.title && <h1 className={styles.title}>{doc.title}</h1>}
      <p className={styles.date}>
        {date === null ? t("date.unknown") : t("date.withZone", { date })}
      </p>

      {doc.text_withheld ? (
        <div className={styles.box}>
          <p>{t("doc.withheld")}</p>
        </div>
      ) : (
        doc.text && (
          <div className={styles.text}>
            {paragraphs(doc.text).map((p, i) => (
              <p key={i}>{p}</p>
            ))}
          </div>
        )
      )}

      {(images > 0 || videos > 0) && (
        <div className={styles.media}>
          <p className={styles.mediaCount}>
            <Glyph name={images > 0 ? "photos" : "videos"} />
            <span>
              {[
                images > 0 ? t("card.photos", { n: images }) : null,
                videos > 0 ? t("card.videos", { n: videos }) : null,
              ]
                .filter((x) => x !== null)
                .join(t("list.separator"))}
            </span>
          </p>
          <p className={styles.mediaNote}>{t("doc.mediaNote")}</p>
          {original && (
            <a className={ui.secondary} href={original} target="_blank" rel="noreferrer">
              {t("doc.seePhotos")}
            </a>
          )}
        </div>
      )}

      <div className={styles.links}>
        {original && (
          <a className={ui.primary} href={original} target="_blank" rel="noreferrer">
            <Glyph name="original" />
            {t("doc.original")}
          </a>
        )}
        {archive && (
          <a className={ui.secondary} href={archive} target="_blank" rel="noreferrer">
            {t("doc.archive")}
          </a>
        )}
      </div>
      <p className={styles.source}>{t("doc.source", { source })}</p>

      <nav className={styles.steps} aria-label={t("doc.nav")}>
        {doc.prev_id ? (
          <Link className={ui.secondary} to={`/d/${doc.prev_id}`} state={keep} rel="prev">
            <span aria-hidden="true">{"\u2190"}</span>
            {t("doc.earlier")}
          </Link>
        ) : (
          <span className={styles.end}>{t("doc.first")}</span>
        )}
        {doc.next_id ? (
          <Link className={ui.secondary} to={`/d/${doc.next_id}`} state={keep} rel="next">
            {t("doc.later")}
            <span aria-hidden="true">{"\u2192"}</span>
          </Link>
        ) : (
          <span className={styles.end}>{t("doc.last")}</span>
        )}
      </nav>
    </>
  );
}
