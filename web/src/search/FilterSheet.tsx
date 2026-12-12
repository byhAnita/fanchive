// The filter sheet (DESIGN 9.1 sketch v1 screen 3, 9.2 7c): years, the list
// filters that have two or more values, sort, then any / not / regex. A draft
// until Apply.
import { useEffect, useState } from "react";
import { useLang, useT } from "../display/DisplayContext";
import type { FieldError } from "../api/errors";
import { IS_STATIC } from "../api/mode";
import type { MessageKey } from "../i18n/messages";
import { FieldMessage } from "./FieldMessage";
import { sourceName } from "./filters";
import type { Choice, FilterChoices } from "./filters";
import type { SourceOut } from "../api/client";
import { splitTerms, withSort } from "./url";
import type { SearchQuery, Sort } from "./url";
import ui from "../ui/controls.module.css";
import sheet from "../ui/sheet.module.css";
import styles from "./FilterSheet.module.css";

interface Draft {
  from: string;
  to: string;
  source: string[];
  platform: string[];
  role: string[];
  sort: Sort;
  any: string;
  not: string;
  regex: string;
}

function draftOf(query: SearchQuery): Draft {
  return {
    from: query.from === null ? "" : String(query.from),
    to: query.to === null ? "" : String(query.to),
    source: query.source,
    platform: query.platform,
    role: query.role,
    sort: query.sort,
    any: query.any.join(" "),
    not: query.not.join(" "),
    regex: query.regex ?? "",
  };
}

/**
 * The query Apply makes: the sheet's fields replaced, the page back to 1. A
 * change of order goes through withSort(), which moves the text between `q` and
 * `all` and, into the relevance ranking, drops any / not / regex (the sheet hides
 * them and says so).
 */
export function applyDraft(query: SearchQuery, draft: Draft): SearchQuery {
  const fields: SearchQuery = {
    ...query,
    from: draft.from === "" ? null : Number(draft.from),
    to: draft.to === "" ? null : Number(draft.to),
    source: draft.source,
    platform: draft.platform,
    role: draft.role,
    any: splitTerms(draft.any),
    not: splitTerms(draft.not),
    regex: draft.regex === "" ? null : draft.regex,
  };
  return withSort(fields, draft.sort);
}

/** The orders the sheet offers: relevance whenever the query has text (API mode). */
export function sheetSorts(query: SearchQuery): Sort[] {
  const text = query.q !== null || query.all.length > 0;
  return !IS_STATIC && text ? ["semantic", "oldest", "newest"] : ["oldest", "newest"];
}

const SORT_LABEL: Record<Sort, MessageKey> = {
  semantic: "results.sort.semantic",
  oldest: "results.sort.oldest",
  newest: "results.sort.newest",
};

const ROLE_KEYS: Record<string, MessageKey> = {
  idol: "role.idol",
  official: "role.official",
  fanclub: "role.fanclub",
  media: "role.media",
  fan: "role.fan",
  unknown: "role.unknown",
};

interface Props {
  query: SearchQuery;
  choices: FilterChoices;
  sources: readonly SourceOut[] | null;
  errors: FieldError[];
  onApply: (query: SearchQuery) => void;
  onClose: () => void;
}

export function FilterSheet({ query, choices, sources, errors, onApply, onClose }: Props) {
  const t = useT();
  const lang = useLang();
  const [draft, setDraft] = useState<Draft>(() => draftOf(query));
  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));
  const errorsFor = (field: string) => errors.filter((e) => e.field === field);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // any / not / regex: API mode only, and not with the relevance ranking (it refuses them)
  const words = !IS_STATIC && draft.sort !== "semantic";
  const years = choices.years;
  const yearSelect = (field: "from" | "to") => (
    <label className={styles.year}>
      {t(field === "from" ? "sheet.from" : "sheet.to")}
      <select
        className={ui.field}
        value={draft[field]}
        onChange={(e) => set({ [field]: e.target.value })}
      >
        <option value="">{t("sheet.anyYear")}</option>
        {draft[field] !== "" && !years.includes(Number(draft[field])) && (
          <option value={draft[field]}>{draft[field]}</option>
        )}
        {years.map((y) => (
          <option key={y} value={String(y)}>
            {y}
          </option>
        ))}
      </select>
    </label>
  );

  const checkList = (
    field: "source" | "platform" | "role",
    legend: MessageKey,
    list: Choice[],
    label: (value: string) => string,
  ) =>
    list.length > 0 && (
      <fieldset className={sheet.group}>
        <legend>{t(legend)}</legend>
        <div className={styles.chips}>
          {list.map((choice) => (
            <label key={choice.value} className={ui.toggleChip}>
              <input
                type="checkbox"
                checked={draft[field].includes(choice.value)}
                onChange={(e) =>
                  set({
                    [field]: e.target.checked
                      ? [...draft[field], choice.value]
                      : draft[field].filter((v) => v !== choice.value),
                  })
                }
              />
              <span>{label(choice.value)}</span>
              <span className={styles.checkCount}>{choice.documents}</span>
            </label>
          ))}
        </div>
      </fieldset>
    );

  const textField = (field: "any" | "not" | "regex", label: MessageKey, hint: MessageKey) => {
    const fieldErrors = errorsFor(field);
    return (
      <label className={styles.text}>
        <span className={styles.textLabel}>{t(label)}</span>
        <input
          type="text"
          value={draft[field]}
          className={field === "regex" ? `${ui.field} ${styles.mono}` : ui.field}
          aria-invalid={fieldErrors.length > 0 || undefined}
          onChange={(e) => set({ [field]: e.target.value })}
        />
        <span className={styles.hint}>{t(hint)}</span>
        {fieldErrors.length > 0 && <FieldMessage errors={fieldErrors} />}
      </label>
    );
  };

  return (
    <div className={sheet.backdrop} onClick={onClose}>
      <div
        className={`${sheet.sheet} ${styles.sheet}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="filter-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className={styles.head}>
          <h2 id="filter-title">{t("sheet.title")}</h2>
          <button type="button" className={ui.iconButton} onClick={onClose}>
            <span className="visually-hidden">{t("sheet.close")}</span>
            <span aria-hidden="true">{"\u00d7"}</span>
          </button>
        </div>
        <div className={styles.body}>
          <fieldset className={sheet.group}>
            <legend>{t("sheet.years")}</legend>
            <div className={styles.years}>
              {yearSelect("from")}
              {yearSelect("to")}
            </div>
            {[...errorsFor("from"), ...errorsFor("to")].length > 0 && (
              <FieldMessage errors={[...errorsFor("from"), ...errorsFor("to")]} />
            )}
          </fieldset>
          {checkList("source", "sheet.sources", choices.source, (v) => sourceName(sources, v, lang))}
          {checkList("platform", "sheet.platforms", choices.platform, (v) => v)}
          {checkList("role", "sheet.roles", choices.role, (v) =>
            ROLE_KEYS[v] ? t(ROLE_KEYS[v]) : v,
          )}
          <fieldset className={sheet.group}>
            <legend>{t("results.sort")}</legend>
            <div className={ui.segmented}>
              {sheetSorts(query).map((sort) => (
                <label key={sort} className={ui.segment}>
                  <input
                    type="radio"
                    name="sort"
                    value={sort}
                    checked={draft.sort === sort}
                    onChange={() => set({ sort })}
                  />
                  <span>{t(SORT_LABEL[sort])}</span>
                </label>
              ))}
            </div>
          </fieldset>
          {words && textField("any", "sheet.any", "sheet.any.hint")}
          {words && textField("not", "sheet.not", "sheet.not.hint")}
          {words && textField("regex", "sheet.regex", "sheet.regex.hint")}
          {!IS_STATIC && !words && <p className={styles.hint}>{t("sheet.rankedNote")}</p>}
        </div>
        <div className={styles.actions}>
          <button
            type="button"
            className={ui.secondary}
            onClick={() =>
              set({ from: "", to: "", source: [], platform: [], role: [], any: "", not: "", regex: "" })
            }
          >
            {t("sheet.clear")}
          </button>
          <button
            type="button"
            className={ui.primary}
            onClick={() => onApply(applyDraft(query, draft))}
          >
            {t("sheet.apply")}
          </button>
        </div>
      </div>
    </div>
  );
}
