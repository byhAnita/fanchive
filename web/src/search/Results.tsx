// The results page, /search (DESIGN 9.2 7c details). The URL is the query.
import { useCallback, useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { fetchSearch, useSources } from "../api/client";
import type { Loaded, SourceOut } from "../api/client";
import { describeError } from "../api/errors";
import type { FieldError } from "../api/errors";
import { useLoad } from "../api/useLoad";
import { IS_STATIC } from "../api/mode";
import { useOnline } from "../api/useOnline";
import { useLang, useT } from "../display/DisplayContext";
import { YearStrip } from "../home/YearStrip";
import { ErrorCard } from "../layout/ErrorCard";
import ui from "../ui/controls.module.css";
import { FieldMessage } from "./FieldMessage";
import { FilterSheet } from "./FilterSheet";
import { filterChoices, sourceName } from "./filters";
import { Pager, pageCount } from "./Pager";
import { ResultCard } from "./ResultCard";
import { FiltersButton, SearchBar } from "./SearchBar";
import {
  canRank,
  fieldText,
  parseSearch,
  plainYear,
  searchHref,
  searchParams,
  sheetActive,
  withSort,
  withText,
} from "./url";
import type { SearchQuery, Sort } from "./url";
import styles from "./Results.module.css";

export function Results() {
  const location = useLocation();
  const parsed = useMemo(() => parseSearch(new URLSearchParams(location.search)), [location.search]);
  // outside the keyed view, so a new search does not load the sources again
  const sources = useSources();
  if (parsed.problems.length > 0) {
    return <LinkProblems query={parsed.query} keys={parsed.problems} />;
  }
  return (
    <SearchView
      key={location.search}
      query={parsed.query}
      sourcesState={sources}
      here={location.pathname + location.search}
    />
  );
}

function LinkProblems({ query, keys }: { query: SearchQuery; keys: string[] }) {
  const t = useT();
  return (
    <section className={styles.page}>
      <div className={`${ui.card} ${styles.notice}`} role="alert">
        <p className={styles.noticeTitle}>{t("url.problems.title")}</p>
        <p>{t("url.problems.body", { keys: keys.join(", ") })}</p>
        <Link to={searchHref(query)}>{t("url.problems.fix")}</Link>
      </div>
    </section>
  );
}

/** The same query with the words and the pattern taken out (static mode's notice). */
export function withoutTerms(query: SearchQuery): SearchQuery {
  return { ...query, all: [], any: [], not: [], regex: null, page: 1 };
}

const SORT_LABEL = {
  semantic: "results.sort.semantic",
  oldest: "results.sort.oldest",
  newest: "results.sort.newest",
} as const;

/** The orders the results page offers: relevance only where it drops nothing (url.ts canRank). */
export function sortChoices(query: SearchQuery): Sort[] {
  return !IS_STATIC && canRank(query) ? ["semantic", "oldest", "newest"] : ["oldest", "newest"];
}

/** Each source's documents in `year`, for the year view's count line. */
function yearSources(sources: readonly SourceOut[], year: number) {
  return sources
    .map((s) => ({ key: s.source_key, n: s.years.find((y) => y.year === year)?.documents ?? 0 }))
    .filter((s) => s.n > 0);
}

interface ViewProps {
  query: SearchQuery;
  sourcesState: Loaded<SourceOut[]>;
  here: string;
}

function SearchView({ query, sourcesState, here }: ViewProps) {
  const t = useT();
  const lang = useLang();
  const navigate = useNavigate();
  const sources = sourcesState.status === "ok" ? sourcesState.data : null;
  const [sheetOpen, setSheetOpen] = useState(false);
  const closeSheet = useCallback(() => setSheetOpen(false), []);

  const apiParams = searchParams(query).toString();
  const { state, retry } = useLoad(
    (signal) => fetchSearch(new URLSearchParams(apiParams), signal),
    apiParams,
  );
  const online = useOnline(retry);
  const problem = state.status === "error" ? describeError(state.error, online) : null;
  const fieldErrors: FieldError[] = problem?.kind === "bad_query" ? problem.fields : [];
  const inBar = (e: FieldError) => e.field === "all" || e.field === "q";
  const barErrors = fieldErrors.filter(inBar);
  const sheetErrors = fieldErrors.filter((e) => !inBar(e));

  const go = (next: SearchQuery) => void navigate(searchHref(next));
  const year = plainYear(query);

  return (
    <section className={styles.page}>
      <h1 className="visually-hidden">{t("results.title")}</h1>
      {IS_STATIC ? (
        <div className={styles.browseBar}>
          <FiltersButton onClick={() => setSheetOpen(true)} on={sheetActive(query)} />
        </div>
      ) : (
        <SearchBar
          initial={fieldText(query)}
          onSearch={(text) => go(withText(query, text))}
          onFilters={() => setSheetOpen(true)}
          filtersOn={sheetActive(query)}
          errors={barErrors}
        />
      )}
      {year !== null && <YearStrip sources={sourcesState} current={year} />}

      {sheetErrors.length > 0 && (
        <div className={`${ui.card} ${styles.notice}`} role="alert">
          <FieldMessage errors={sheetErrors} />
          <button type="button" className={`${ui.secondary} ${styles.edit}`} onClick={() => setSheetOpen(true)}>
            {t("error.edit")}
          </button>
        </div>
      )}
      {problem && problem.kind !== "bad_query" && <ErrorCard problem={problem} onRetry={retry} />}
      {problem?.kind === "search_unavailable" && (
        <Link className={styles.browseLink} to={searchHref(withoutTerms(query))}>
          {t("error.searchLater.browse")}
        </Link>
      )}
      {problem?.kind === "semantic_unavailable" && (
        <Link className={styles.browseLink} to={searchHref(withSort(query, "newest"))}>
          {t("error.semanticOff.newest")}
        </Link>
      )}

      {state.status === "loading" && (
        <ol className={styles.list} aria-busy="true" aria-label={t("results.loading")}>
          {[0, 1, 2].map((i) => (
            <li key={i} className={`${ui.card} ${styles.skeleton}`}>
              <span />
              <span />
              <span />
            </li>
          ))}
        </ol>
      )}

      {state.status === "ok" && (
        <>
          <div className={styles.bar}>
            <p className={styles.count}>
              {year !== null
                ? t("results.yearCount", { year, n: state.data.total })
                : query.sort === "semantic"
                  ? t("results.rankedCount", { n: state.data.total })
                  : t("results.count", { n: state.data.total })}
              {year !== null &&
                sources &&
                yearSources(sources, year).map((s) => (
                  <span key={s.key} className={styles.perSource}>
                    {t("results.sourceCount", { name: sourceName(sources, s.key, lang), n: s.n })}
                  </span>
                ))}
            </p>
            <nav className={ui.segmented} aria-label={t("results.sort")}>
              {sortChoices(query).map((sort) => (
                <Link
                  key={sort}
                  className={ui.segment}
                  to={searchHref(withSort(query, sort))}
                  aria-current={query.sort === sort ? "true" : undefined}
                >
                  {t(SORT_LABEL[sort])}
                </Link>
              ))}
            </nav>
          </div>
          {state.data.total === 0 && (
            <div className={`${ui.card} ${styles.notice}`}>
              <p className={styles.noticeTitle}>{t("results.empty.title")}</p>
              <p>{t("results.empty.body")}</p>
            </div>
          )}
          {state.data.total > 0 && state.data.results.length === 0 && (
            <div className={`${ui.card} ${styles.notice}`}>
              <p>{t("results.pastEnd")}</p>
              <Link
                to={searchHref({
                  ...query,
                  page: pageCount(state.data.total, state.data.page_size),
                })}
              >
                {t("results.lastPage")}
              </Link>
            </div>
          )}
          <ol className={styles.list}>
            {state.data.results.map((result) => (
              <li key={result.id}>
                <ResultCard result={result} sources={sources} from={here} />
              </li>
            ))}
          </ol>
          <Pager query={query} total={state.data.total} pageSize={state.data.page_size} />
        </>
      )}

      {sheetOpen && (
        <FilterSheet
          query={query}
          choices={filterChoices(sources ?? [])}
          sources={sources}
          errors={sheetErrors}
          onApply={(next) => {
            setSheetOpen(false);
            go(next);
          }}
          onClose={closeSheet}
        />
      )}
    </section>
  );
}
