// Calls to the Fanchive API, typed from web/openapi.json (src/generated/api.ts,
// rebuilt by `npm run gen`). A renamed API field is a type error here.
import { useEffect, useState } from "react";
import type { components } from "../generated/api";

export type SourceOut = components["schemas"]["SourceOut"];
export type ServiceUnavailable = components["schemas"]["ServiceUnavailable"];

/** Empty in dev: the Vite server proxies /api. Set for the deployed build (Phase 2). */
const API_BASE = import.meta.env.VITE_API_BASE ?? "";

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(API_BASE + path, signal ? { signal } : {});
  if (!response.ok) {
    throw new ApiError(response.status, `${path}: HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

export function fetchSources(signal?: AbortSignal): Promise<SourceOut[]> {
  return getJson<SourceOut[]>("/api/sources", signal);
}

export type Loaded<T> =
  | { status: "loading" }
  | { status: "ok"; data: T }
  | { status: "error"; error: unknown };

export function useSources(): Loaded<SourceOut[]> {
  const [state, setState] = useState<Loaded<SourceOut[]>>({ status: "loading" });
  useEffect(() => {
    const controller = new AbortController();
    fetchSources(controller.signal).then(
      (data) => setState({ status: "ok", data }),
      (error: unknown) => {
        if (!controller.signal.aborted) {
          setState({ status: "error", error });
        }
      },
    );
    return () => controller.abort();
  }, []);
  return state;
}
