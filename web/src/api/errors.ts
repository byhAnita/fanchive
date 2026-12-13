// What went wrong, in the app's terms (DESIGN 9.2 7c details, the error table).
// The 503 kind comes from the body's `type`, never from its `detail` text.
import { ApiError, NetworkError, SearchUnavailable } from "./failures";

/** A refused query parameter, from FastAPI's 422 `detail[]`. */
export interface FieldError {
  /** The query parameter (`loc[1]`), e.g. "regex"; "" when the API named none. */
  field: string;
  /** The API's error type, e.g. "bad_regex". */
  type: string;
  /** The API's own message (English; Postgres's for a bad regex). */
  message: string;
}

export type Problem =
  | { kind: "bad_query"; fields: FieldError[] }
  | { kind: "database" }
  | { kind: "timeout" }
  | { kind: "rate_limited" }
  | { kind: "not_found" }
  | { kind: "offline" }
  | { kind: "unreachable" }
  | { kind: "search_unavailable" }
  | { kind: "semantic_unavailable" }
  | { kind: "unknown"; status: number | null };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fieldErrors(body: unknown): FieldError[] | null {
  if (!isRecord(body) || !Array.isArray(body.detail)) {
    return null;
  }
  const fields: FieldError[] = [];
  for (const entry of body.detail) {
    if (!isRecord(entry)) {
      return null;
    }
    const loc = Array.isArray(entry.loc) ? entry.loc : [];
    const field = loc[0] === "query" && typeof loc[1] === "string" ? loc[1] : "";
    fields.push({
      field,
      type: typeof entry.type === "string" ? entry.type : "",
      message: typeof entry.msg === "string" ? entry.msg : "",
    });
  }
  return fields.length > 0 ? fields : null;
}

/**
 * Map a failed call to what the page shows. `notFoundOn422`: a 422 means a bad
 * id rather than a bad query (the document page).
 */
export function describeError(error: unknown, online: boolean, notFoundOn422 = false): Problem {
  if (error instanceof SearchUnavailable) {
    return { kind: "search_unavailable" };
  }
  if (error instanceof NetworkError) {
    return online ? { kind: "unreachable" } : { kind: "offline" };
  }
  if (!(error instanceof ApiError)) {
    return { kind: "unknown", status: null };
  }
  if (error.status === 404 || (error.status === 422 && notFoundOn422)) {
    return { kind: "not_found" };
  }
  if (error.status === 422) {
    const fields = fieldErrors(error.body);
    return fields ? { kind: "bad_query", fields } : { kind: "unknown", status: 422 };
  }
  if (error.status === 503 && isRecord(error.body)) {
    if (error.body.type === "database_unavailable") {
      return { kind: "database" };
    }
    if (error.body.type === "search_timeout") {
      return { kind: "timeout" };
    }
    if (error.body.type === "semantic_unavailable") {
      return { kind: "semantic_unavailable" };
    }
  }
  if (error.status === 429 && isRecord(error.body) && error.body.type === "rate_limited") {
    return { kind: "rate_limited" };
  }
  return { kind: "unknown", status: error.status };
}

/** Whether trying the same call again can help. */
export function canRetry(problem: Problem): boolean {
  return (
    problem.kind === "database" ||
    problem.kind === "unreachable" ||
    problem.kind === "rate_limited" ||
    problem.kind === "unknown"
  );
}

/** What went wrong with a fact-check call (DESIGN 10.1, 3-4 details, "Errors"). */
export type CheckProblemKind =
  | "key_refused"
  | "balance"
  | "rate_limited"
  | "provider_rate_limited"
  | "agent_busy"
  | "agent_unavailable"
  | "provider_timeout"
  | "bad_model_output"
  | "provider_error"
  | "claim_length"
  | "database"
  | "offline"
  | "unreachable"
  | "unknown";

export interface CheckProblem {
  kind: CheckProblemKind;
  /** LLM calls already made, each possibly billed; 0 when none or unknown. */
  attempts: number;
  /** The HTTP status, for the unknown case; null when there was no answer. */
  status: number | null;
}

const AGENT_TYPES: Record<string, CheckProblemKind> = {
  missing_key: "key_refused",
  provider_auth: "key_refused",
  provider_balance: "balance",
  provider_rate_limited: "provider_rate_limited",
  provider_timeout: "provider_timeout",
  provider_error: "provider_error",
  bad_model_output: "bad_model_output",
  rate_limited: "rate_limited",
  agent_busy: "agent_busy",
  agent_unavailable: "agent_unavailable",
  database_unavailable: "database",
};

/** Map a failed providers or verify call by the body's `type`, never by its text. */
export function describeCheckError(error: unknown, online: boolean): CheckProblem {
  if (error instanceof NetworkError) {
    return { kind: online ? "unreachable" : "offline", attempts: 0, status: null };
  }
  if (!(error instanceof ApiError)) {
    return { kind: "unknown", attempts: 0, status: null };
  }
  const body = isRecord(error.body) ? error.body : {};
  const attempts = typeof body.attempts === "number" && body.attempts > 0 ? body.attempts : 0;
  const mapped =
    typeof body.type === "string" && Object.hasOwn(AGENT_TYPES, body.type) ? AGENT_TYPES[body.type] : undefined;
  if (mapped !== undefined) {
    return { kind: mapped, attempts, status: error.status };
  }
  if (error.status === 422) {
    return { kind: "claim_length", attempts, status: 422 };
  }
  return { kind: "unknown", attempts, status: error.status };
}
