// The search URL is the query (DESIGN 9.2 7b/7c): the same parameter names as
// the API, so a shared link is the search. One module maps URL to query and back.

export type Sort = "newest" | "oldest" | "semantic";

export interface SearchQuery {
  /** Free text as typed, ranked by relevance; only with sort=semantic (DESIGN 10.1 step 2). */
  q: string | null;
  all: string[];
  any: string[];
  not: string[];
  regex: string | null;
  from: number | null;
  to: number | null;
  platform: string[];
  source: string[];
  role: string[];
  lang: string[];
  sort: Sort;
  page: number;
}

export const EMPTY_QUERY: SearchQuery = {
  q: null,
  all: [],
  any: [],
  not: [],
  regex: null,
  from: null,
  to: null,
  platform: [],
  source: [],
  role: [],
  lang: [],
  sort: "newest",
  page: 1,
};

const LISTS = ["all", "any", "not", "platform", "source", "role", "lang"] as const;
type ListKey = (typeof LISTS)[number];
const SINGLES = ["q", "regex", "from", "to", "sort", "page"] as const;
const KNOWN: ReadonlySet<string> = new Set<string>([...LISTS, ...SINGLES]);

/**
 * Split typed text into terms on white space. JavaScript's \s already includes
 * the ideographic space U+3000 that zh keyboards type (url.test.ts checks it).
 */
export function splitTerms(text: string): string[] {
  return text.split(/\s+/u).filter((term) => term !== "");
}

function readInt(value: string): number | null {
  return /^[0-9]+$/.test(value) ? Number(value) : null;
}

/**
 * Read a search URL. A key the app does not know, or a value it cannot read, is
 * a problem (named by its key), never dropped: dropping one widens the query.
 * Ranges (years, term length) are the API's to check.
 */
export function parseSearch(params: URLSearchParams): { query: SearchQuery; problems: string[] } {
  const problems = new Set<string>();
  const query: SearchQuery = { ...EMPTY_QUERY };
  for (const key of new Set(params.keys())) {
    if (!KNOWN.has(key)) {
      problems.add(key);
    }
  }
  for (const key of LISTS) {
    query[key] = params.getAll(key);
  }
  const single = (key: (typeof SINGLES)[number]): string | null => {
    const values = params.getAll(key);
    if (values.length > 1) {
      problems.add(key);
    }
    return values.length === 1 ? values[0]! : null;
  };
  query.q = single("q");
  query.regex = single("regex");
  for (const key of ["from", "to"] as const) {
    const raw = single(key);
    if (raw !== null) {
      query[key] = readInt(raw);
      if (query[key] === null) {
        problems.add(key);
      }
    }
  }
  const sort = single("sort");
  if (sort === "newest" || sort === "oldest" || sort === "semantic") {
    query.sort = sort;
  } else if (sort !== null) {
    problems.add("sort");
  }
  const page = single("page");
  if (page !== null) {
    const n = readInt(page);
    if (n === null || n < 1) {
      problems.add("page");
    } else {
      query.page = n;
    }
  }
  return { query, problems: [...problems].sort() };
}

/** The URL (and API) parameters for a query; defaults are left out. */
export function searchParams(query: SearchQuery): URLSearchParams {
  const params = new URLSearchParams();
  if (query.q !== null) {
    params.set("q", query.q);
  }
  const add = (key: ListKey) => {
    for (const value of query[key]) {
      params.append(key, value);
    }
  };
  add("all");
  add("any");
  add("not");
  if (query.regex !== null) {
    params.set("regex", query.regex);
  }
  if (query.from !== null) {
    params.set("from", String(query.from));
  }
  if (query.to !== null) {
    params.set("to", String(query.to));
  }
  add("platform");
  add("source");
  add("role");
  add("lang");
  if (query.sort !== "newest") {
    params.set("sort", query.sort);
  }
  if (query.page !== 1) {
    params.set("page", String(query.page));
  }
  return params;
}

export function searchHref(query: SearchQuery): string {
  const params = searchParams(query).toString();
  return params === "" ? "/search" : `/search?${params}`;
}

/**
 * The query the home search box makes: the text ranked by relevance (DESIGN 10.1
 * step 3), or everything oldest first when the box is empty.
 */
export function boxQuery(text: string): SearchQuery {
  return withText(EMPTY_QUERY, text, "semantic");
}

/**
 * The query after the search field is submitted with `text`, page back to 1.
 * Ranked by relevance, the text goes to `q` as typed (trimmed only: the model was
 * measured on raw text); in date order it is split into `all` terms. Empty text
 * leaves no text, so a relevance ranking falls back to oldest first.
 */
export function withText(query: SearchQuery, text: string, sort: Sort = query.sort): SearchQuery {
  const trimmed = text.trim();
  if (sort === "semantic") {
    return trimmed === ""
      ? { ...query, q: null, all: [], sort: "oldest", page: 1 }
      : { ...query, q: trimmed, all: [], sort, page: 1 };
  }
  return { ...query, q: null, all: splitTerms(trimmed), sort, page: 1 };
}

/**
 * Whether the relevance ranking can be offered without dropping a condition:
 * words to rank, and none of any / not / regex, which the ranking refuses.
 */
export function canRank(query: SearchQuery): boolean {
  if (query.sort === "semantic") {
    return true;
  }
  return query.all.length > 0 && query.any.length === 0 && query.not.length === 0 && query.regex === null;
}

/**
 * The query in another order, page back to 1. Into the relevance ranking the
 * `all` terms joined by a space become `q`; out of it `q` is split into `all`
 * terms. Call it into "semantic" only when canRank() says so.
 */
export function withSort(query: SearchQuery, sort: Sort): SearchQuery {
  if (sort === query.sort) {
    return { ...query, page: 1 };
  }
  if (sort === "semantic") {
    return withText({ ...query, any: [], not: [], regex: null }, query.all.join(" "), sort);
  }
  if (query.sort === "semantic") {
    return withText(query, query.q ?? "", sort);
  }
  return { ...query, sort, page: 1 };
}

/** The text the search field shows for a query. */
export function fieldText(query: SearchQuery): string {
  return query.q ?? query.all.join(" ");
}

/** The year `from` = `to`, when the query is that and nothing else narrows it. */
export function plainYear(query: SearchQuery): number | null {
  if (query.from === null || query.from !== query.to) {
    return null;
  }
  const narrowed =
    query.q !== null || query.regex !== null || LISTS.some((key) => query[key].length > 0);
  return narrowed ? null : query.from;
}

/** Whether any field kept in the filter sheet is set (the filters button's dot). */
export function sheetActive(query: SearchQuery): boolean {
  return (
    query.any.length > 0 ||
    query.not.length > 0 ||
    query.regex !== null ||
    query.from !== null ||
    query.to !== null ||
    query.platform.length > 0 ||
    query.source.length > 0 ||
    query.role.length > 0 ||
    query.lang.length > 0
  );
}
