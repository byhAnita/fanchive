// The error states (DESIGN 9.1 sketch v1 screen 6, 9.2 7c error table), except
// a refused query field, which is shown next to its field.
import { useT } from "../display/DisplayContext";
import { canRetry } from "../api/errors";
import { IS_STATIC } from "../api/mode";
import type { Problem } from "../api/errors";
import type { MessageKey } from "../i18n/messages";
import ui from "../ui/controls.module.css";
import styles from "./ErrorCard.module.css";

const TEXT: Record<Exclude<Problem["kind"], "bad_query" | "unknown">, [MessageKey, MessageKey]> = {
  database: ["error.database.title", "error.database.body"],
  timeout: ["error.timeout.title", "error.timeout.body"],
  rate_limited: ["error.rateLimited.title", "error.rateLimited.body"],
  not_found: ["error.notFound.title", "error.notFound.body"],
  // Static mode: year views and posts come from archive.json, which is not
  // cached, so offline loses reading too, not only search (DESIGN 11.2).
  offline: [
    "error.offline.title",
    IS_STATIC ? "error.offline.bodyStatic" : "error.offline.body",
  ],
  unreachable: ["error.unreachable.title", "error.unreachable.body"],
  search_unavailable: ["error.searchLater.title", "error.searchLater.body"],
  semantic_unavailable: ["error.semanticOff.title", "error.semanticOff.body"],
};

export function ErrorCard({ problem, onRetry }: { problem: Problem; onRetry?: () => void }) {
  const t = useT();
  let title: string;
  let body: string;
  if (problem.kind === "unknown") {
    title = t("error.unknown.title");
    body =
      problem.status === null
        ? t("error.unknown.body")
        : t("error.unknown.status", { status: problem.status });
  } else if (problem.kind === "bad_query") {
    title = t("error.badField");
    body = problem.fields.map((f) => f.message).join(" ");
  } else {
    const [titleKey, bodyKey] = TEXT[problem.kind];
    title = t(titleKey);
    body = t(bodyKey);
  }
  return (
    <div className={`${ui.card} ${styles.card}`} role="alert">
      <p className={styles.title}>{title}</p>
      <p className={styles.body}>{body}</p>
      {onRetry && canRetry(problem) && (
        <button type="button" className={`${ui.secondary} ${styles.retry}`} onClick={onRetry}>
          {t("error.retry")}
        </button>
      )}
    </div>
  );
}
