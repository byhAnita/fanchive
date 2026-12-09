// One search result (DESIGN 9.2 7c): source colour, source, date, title and
// snippet with the hits marked, the photo / video chips.
import { Link } from "react-router";
import type { SearchResult, Segment, SourceOut } from "../api/client";
import { useLang, useT } from "../display/DisplayContext";
import { shanghaiDate } from "./dates";
import { sourceName } from "./filters";
import { sourceColor } from "../theme/palette";
import { Glyph } from "../ui/Glyph";
import ui from "../ui/controls.module.css";
import styles from "./ResultCard.module.css";

const ELLIPSIS = "\u2026";

export function Segments({ segments }: { segments: readonly Segment[] }) {
  return (
    <>
      {segments.map((segment, index) =>
        segment.hit ? <mark key={index}>{segment.text}</mark> : <span key={index}>{segment.text}</span>,
      )}
    </>
  );
}

interface Props {
  result: SearchResult;
  sources: readonly SourceOut[] | null;
  /** The results URL, so the document page can link back to it. */
  from: string;
}

export function ResultCard({ result, sources, from }: Props) {
  const t = useT();
  const lang = useLang();
  const { snippet } = result;
  const hasSnippet = snippet.segments.length > 0;
  const hasTitle = result.title !== null && result.title.length > 0;
  const hasMedia = result.image_count > 0 || result.video_count > 0;
  const date = shanghaiDate(result.published_at, result.date_precision);
  return (
    <Link
      to={`/d/${result.id}`}
      state={{ from }}
      className={styles.card}
      style={{ "--src": sourceColor(result.platform) } as Record<string, string>}
    >
      <span className={styles.meta}>
        <span className={styles.dot} aria-hidden="true" />
        <span>{sourceName(sources, result.source_key, lang)}</span>
        <span aria-hidden="true">{"\u00b7"}</span>
        <span>{date ?? t("date.unknown")}</span>
      </span>
      {hasTitle && (
        <span className={styles.title}>
          <Segments segments={result.title!} />
        </span>
      )}
      {hasSnippet && (
        <span className={styles.snippet}>
          {snippet.cut_before && ELLIPSIS}
          <Segments segments={snippet.segments} />
          {snippet.cut_after && ELLIPSIS}
        </span>
      )}
      {hasMedia && (
        <span className={styles.chips}>
          {result.image_count > 0 && (
            <span className={ui.chip}>
              <Glyph name="photos" />
              <span>{t("card.photos", { n: result.image_count })}</span>
            </span>
          )}
          {result.video_count > 0 && (
            <span className={ui.chip}>
              <Glyph name="videos" />
              <span>{t("card.videos", { n: result.video_count })}</span>
            </span>
          )}
        </span>
      )}
      {!hasTitle && !hasSnippet && !hasMedia && (
        <span className={styles.empty}>{t("card.noText")}</span>
      )}
    </Link>
  );
}
