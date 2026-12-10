// The search field (DESIGN 9.1 item 1, 9.3): one pill holding the glyph, the
// field, the clear button and the search button; spaces split it into `all`
// terms. On the results page the filters button sits next to it.
import { useState } from "react";
import type { FormEvent } from "react";
import { useT } from "../display/DisplayContext";
import type { FieldError } from "../api/errors";
import { Glyph } from "../ui/Glyph";
import ui from "../ui/controls.module.css";
import { FieldMessage } from "./FieldMessage";
import styles from "./SearchBar.module.css";

interface Props {
  initial: string;
  onSearch: (text: string) => void;
  /** Shows the filters button when given. */
  onFilters?: () => void;
  filtersOn?: boolean;
  errors?: FieldError[];
}

export function SearchBar({ initial, onSearch, onFilters, filtersOn = false, errors = [] }: Props) {
  const t = useT();
  const [text, setText] = useState(initial);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSearch(text);
  };
  const invalid = errors.length > 0;
  return (
    <form role="search" className={styles.form} onSubmit={submit}>
      <div className={styles.row}>
        <div className={styles.pill} data-invalid={invalid || undefined}>
          <Glyph name="search" />
          <label className={styles.field}>
            <span className="visually-hidden">{t("search.label")}</span>
            <input
              type="search"
              value={text}
              placeholder={t("search.placeholder")}
              aria-invalid={invalid || undefined}
              aria-describedby={invalid ? "search-error" : undefined}
              onChange={(event) => setText(event.target.value)}
            />
          </label>
          {text !== "" && (
            <button type="button" className={styles.clear} onClick={() => setText("")}>
              <span className="visually-hidden">{t("search.clear")}</span>
              <span aria-hidden="true">{"\u00d7"}</span>
            </button>
          )}
          <button type="submit" className={`${ui.primary} ${styles.submit}`}>
            {t("search.submit")}
          </button>
        </div>
        {onFilters && <FiltersButton onClick={onFilters} on={filtersOn} />}
      </div>
      {invalid && <FieldMessage id="search-error" errors={errors} />}
    </form>
  );
}

/** The filters button; static mode shows it without the search field (DESIGN 11.2). */
export function FiltersButton({ onClick, on }: { onClick: () => void; on: boolean }) {
  const t = useT();
  return (
    <button
      type="button"
      className={`${ui.secondary} ${styles.filters}`}
      onClick={onClick}
      aria-label={on ? t("search.filtersOn") : t("search.filters")}
    >
      <Glyph name="filters" />
      <span>{t("search.filters")}</span>
      {on && <span className={styles.dot} aria-hidden="true" />}
    </button>
  );
}
