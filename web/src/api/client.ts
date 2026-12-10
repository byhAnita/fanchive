// Calls to the Fanchive API, typed from web/openapi.json (src/generated/api.ts,
// rebuilt by `npm run gen`). A renamed API field is a type error here.
import type { components } from "../generated/api";
import { ApiError, NetworkError } from "./failures";
import { IS_STATIC, STATIC_DATA } from "./mode";
import { archiveDocument, archiveSearch, archiveSources, loadArchive } from "./static";
import type { Archive } from "./static";
import { useLoad } from "./useLoad";
import type { Loaded } from "./useLoad";

export type SourceOut = components["schemas"]["SourceOut"];
export type ServiceUnavailable = components["schemas"]["ServiceUnavailable"];
export type SearchPage = components["schemas"]["SearchPage"];
export type SearchResult = components["schemas"]["SearchResult"];
export type Segment = components["schemas"]["Segment"];
export type DocumentOut = components["schemas"]["DocumentOut"];
export type { Loaded };
export { ApiError, NetworkError, SearchUnavailable } from "./failures";

/** Empty in dev: the Vite server proxies /api. Set for a deployed API build (DESIGN 11). */
const API_BASE = import.meta.env.VITE_API_BASE ?? "";

async function readBody(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_BASE + path, signal ? { signal } : {});
  } catch (error) {
    if (signal?.aborted) {
      throw error;
    }
    throw new NetworkError(`${path}: ${String(error)}`);
  }
  if (!response.ok) {
    throw new ApiError(response.status, await readBody(response), `${path}: HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

/** Static mode (DESIGN 11.2): the archive file, under the app's base path. */
function archive(): Promise<Archive> {
  return loadArchive(import.meta.env.BASE_URL + (STATIC_DATA ?? ""));
}

export function fetchSources(signal?: AbortSignal): Promise<SourceOut[]> {
  if (IS_STATIC) {
    return archive().then(archiveSources);
  }
  return getJson<SourceOut[]>("/api/sources", signal);
}

export function fetchSearch(params: URLSearchParams, signal?: AbortSignal): Promise<SearchPage> {
  if (IS_STATIC) {
    return archive().then((a) => archiveSearch(a, params));
  }
  return getJson<SearchPage>(`/api/search?${params.toString()}`, signal);
}

export function fetchDocument(id: string, signal?: AbortSignal): Promise<DocumentOut> {
  if (IS_STATIC) {
    return archive().then((a) => archiveDocument(a, id));
  }
  return getJson<DocumentOut>(`/api/documents/${encodeURIComponent(id)}`, signal);
}

export function useSources(): Loaded<SourceOut[]> {
  return useLoad(fetchSources, "sources").state;
}
