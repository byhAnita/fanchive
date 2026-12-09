// Calls to the Fanchive API, typed from web/openapi.json (src/generated/api.ts,
// rebuilt by `npm run gen`). A renamed API field is a type error here.
import type { components } from "../generated/api";
import { useLoad } from "./useLoad";
import type { Loaded } from "./useLoad";

export type SourceOut = components["schemas"]["SourceOut"];
export type ServiceUnavailable = components["schemas"]["ServiceUnavailable"];
export type SearchPage = components["schemas"]["SearchPage"];
export type SearchResult = components["schemas"]["SearchResult"];
export type Segment = components["schemas"]["Segment"];
export type DocumentOut = components["schemas"]["DocumentOut"];
export type { Loaded };

/** Empty in dev: the Vite server proxies /api. Set for the deployed build (Phase 2). */
const API_BASE = import.meta.env.VITE_API_BASE ?? "";

/** The API answered with an error status; `body` is its parsed JSON, or null. */
export class ApiError extends Error {
  readonly status: number;
  readonly body: unknown;
  constructor(status: number, body: unknown, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

/** The request never got an answer (offline, server down, DNS). */
export class NetworkError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "NetworkError";
  }
}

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

export function fetchSources(signal?: AbortSignal): Promise<SourceOut[]> {
  return getJson<SourceOut[]>("/api/sources", signal);
}

export function fetchSearch(params: URLSearchParams, signal?: AbortSignal): Promise<SearchPage> {
  return getJson<SearchPage>(`/api/search?${params.toString()}`, signal);
}

export function fetchDocument(id: string, signal?: AbortSignal): Promise<DocumentOut> {
  return getJson<DocumentOut>(`/api/documents/${encodeURIComponent(id)}`, signal);
}

export function useSources(): Loaded<SourceOut[]> {
  return useLoad(fetchSources, "sources").state;
}
