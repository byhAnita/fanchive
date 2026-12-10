// Static mode (DESIGN 11.2): the API's three answers from archive.json, which
// `fanchive export-static` wrote from the API's own functions. Nothing here
// decides order, year or what is public: rows are already in the API's `oldest`
// order with their Asia/Shanghai year; this module only filters by equality,
// reverses for `newest`, and slices pages.
import type { components } from "../generated/api";
import { ApiError, NetworkError, SearchUnavailable } from "./failures";

export type Archive = components["schemas"]["Archive"];
type SearchPage = components["schemas"]["SearchPage"];
type SearchResult = components["schemas"]["SearchResult"];
type DocumentOut = components["schemas"]["DocumentOut"];
type SourceOut = components["schemas"]["SourceOut"];

export const ARCHIVE_VERSION = 1;
const PAGE_SIZE = 20; // the API's defaults and limit (search/query.py)
const MAX_PAGE_SIZE = 50;
const TERMS = ["all", "any", "not", "regex"] as const;
const FILTERS = ["source", "platform", "role", "lang"] as const;
const KNOWN = new Set<string>([...TERMS, ...FILTERS, "from", "to", "sort", "page", "page_size"]);

/** A refused parameter, in the shape of the API's own 422. */
function refused(key: string, msg: string): ApiError {
  const body = { detail: [{ type: "static_mode", loc: ["query", key], msg }] };
  return new ApiError(422, body, `${key}: ${msg}`);
}

function readInt(params: URLSearchParams, key: string, fallback: number, min: number, max: number): number {
  const values = params.getAll(key);
  if (values.length === 0) {
    return fallback;
  }
  const raw = values[0]!;
  const n = Number(raw);
  if (values.length > 1 || !/^[0-9]+$/.test(raw) || n < min || n > max) {
    throw refused(key, `must be one whole number from ${min} to ${max}`);
  }
  return n;
}

export function archiveSearch(archive: Archive, params: URLSearchParams): SearchPage {
  if (TERMS.some((key) => params.getAll(key).some((value) => value !== ""))) {
    throw new SearchUnavailable("static mode browses by year and source; search comes later");
  }
  for (const key of params.keys()) {
    if (!KNOWN.has(key)) {
      throw refused(key, "unknown parameter");
    }
  }
  const from = readInt(params, "from", -Infinity, 0, 9999);
  const to = readInt(params, "to", Infinity, 0, 9999);
  const page = readInt(params, "page", 1, 1, Number.MAX_SAFE_INTEGER);
  const pageSize = readInt(params, "page_size", PAGE_SIZE, 1, MAX_PAGE_SIZE);
  if (from > to) {
    throw refused("from", `from ${from} is after to ${to}`);
  }
  const sort = params.get("sort") ?? "newest";
  if (sort !== "newest" && sort !== "oldest") {
    throw refused("sort", "must be newest or oldest");
  }
  const lang = new Map(archive.documents.map((d) => [d.id, d.lang]));
  const wanted = Object.fromEntries(FILTERS.map((key) => [key, new Set(params.getAll(key))]));
  const matches = (value: string | undefined, key: (typeof FILTERS)[number]) =>
    wanted[key]!.size === 0 || (value !== undefined && wanted[key]!.has(value));

  const rows = archive.rows.filter(
    (row) =>
      row.year >= from &&
      row.year <= to &&
      matches(row.source_key, "source") &&
      matches(row.platform, "platform") &&
      matches(row.role, "role") &&
      matches(lang.get(row.id), "lang"),
  );
  if (sort === "newest") {
    rows.reverse(); // the API's newest order is exactly oldest reversed (DESIGN 11.2)
  }
  const start = (page - 1) * pageSize;
  const results = rows.slice(start, start + pageSize).map(withoutYear);
  return { total: rows.length, page, page_size: pageSize, results };
}

/** A row as /api/search sends it: the archive's own `year` field taken off. */
function withoutYear(row: Archive["rows"][number]): SearchResult {
  const result: SearchResult & { year?: number } = { ...row };
  delete result.year;
  return result;
}

export function archiveDocument(archive: Archive, id: string): DocumentOut {
  const doc = archive.documents.find((d) => d.id === id);
  if (doc === undefined) {
    throw new ApiError(404, { detail: "document not found" }, `/d/${id}: not in the archive`);
  }
  return doc;
}

export function archiveSources(archive: Archive): SourceOut[] {
  return archive.sources;
}

let pending: Promise<Archive> | null = null;

/**
 * Fetch the archive once per page load and keep it in memory. Not aborted by
 * one caller (others share it); a failure is forgotten so a retry fetches again.
 */
export function loadArchive(url: string): Promise<Archive> {
  pending ??= fetchArchive(url).catch((error: unknown) => {
    pending = null;
    throw error;
  });
  return pending;
}

async function fetchArchive(url: string): Promise<Archive> {
  let response: Response;
  try {
    response = await fetch(url);
  } catch (error) {
    throw new NetworkError(`${url}: ${String(error)}`);
  }
  if (!response.ok) {
    throw new ApiError(response.status, null, `${url}: HTTP ${response.status}`);
  }
  const archive = (await response.json()) as Archive;
  const version: unknown = archive.version; // the file is not checked by the type
  if (version !== ARCHIVE_VERSION) {
    throw new Error(`${url}: archive version ${String(version)}, this app reads ${ARCHIVE_VERSION}`);
  }
  return archive;
}

/** For tests: forget the loaded archive. */
export function forgetArchive(): void {
  pending = null;
}
