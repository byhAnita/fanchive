// The search URL is the query (DESIGN 9.2 7b/7c): the same parameter names as
// the API, so a shared link is the search. One module maps URL to query and back.

export type Sort = "newest" | "oldest";

export interface SearchQuery {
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
const SINGLES = ["regex", "from", "to", "sort", "page"] as const;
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
  if (sort === "newest" || sort === "oldest") {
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

/** The query the home search box makes: terms, or everything oldest first. */
export function boxQuery(text: string): SearchQuery {
  const all = splitTerms(text);
  return all.length > 0 ? { ...EMPTY_QUERY, all } : { ...EMPTY_QUERY, sort: "oldest" };
}

/** The year `from` = `to`, when the query is that and nothing else narrows it. */
export function plainYear(query: SearchQuery): number | null {
  if (query.from === null || query.from !== query.to) {
    return null;
  }
  const narrowed =
    query.regex !== null || LISTS.some((key) => query[key].length > 0);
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
