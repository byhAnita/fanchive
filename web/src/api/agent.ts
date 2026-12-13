// The fact-check calls (DESIGN 10.1, 3-4 details). The visitor's key goes only
// into the Authorization header: never into a URL, a body, an error message or
// the console.
import type { components } from "../generated/api";
import { getJson } from "./client";
import { ApiError, NetworkError } from "./failures";

export type ProviderOut = components["schemas"]["ProviderOut"];
export type ModelOut = components["schemas"]["ModelOut"];
export type VerifyRequest = components["schemas"]["VerifyRequest"];
export type VerifyResponse = components["schemas"]["VerifyResponse"];
export type Verdict = VerifyResponse["verdict"];
export type Citation = components["schemas"]["Citation"];
export type RetrievedDoc = components["schemas"]["RetrievedDoc"];
export type VerifyUsage = components["schemas"]["VerifyUsage"];

const API_BASE = import.meta.env.VITE_API_BASE ?? "";
const VERIFY_PATH = "/api/agent/verify";

export function fetchProviders(signal?: AbortSignal): Promise<ProviderOut[]> {
  return getJson<ProviderOut[]>("/api/agent/providers", signal);
}

async function readBody(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

/** One check. No retry here: every call may be billed to the visitor. */
export async function postVerify(
  body: VerifyRequest,
  key: string,
  signal?: AbortSignal,
): Promise<VerifyResponse> {
  let response: Response;
  try {
    response = await fetch(API_BASE + VERIFY_PATH, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
      body: JSON.stringify(body),
      ...(signal ? { signal } : {}),
    });
  } catch (error) {
    if (signal?.aborted) {
      throw error;
    }
    // Only the path: the browser's message is not ours to pass on.
    throw new NetworkError(`${VERIFY_PATH}: no answer`);
  }
  if (!response.ok) {
    throw new ApiError(response.status, await readBody(response), `${VERIFY_PATH}: HTTP ${response.status}`);
  }
  return (await response.json()) as VerifyResponse;
}
