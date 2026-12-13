import { describe, expect, it } from "vitest";
import { ApiError, NetworkError } from "./client";
import { canRetry, describeCheckError, describeError } from "./errors";

const api = (status: number, body: unknown) => new ApiError(status, body, "x");

describe("describeError", () => {
  it("maps each 422 entry to its query field", () => {
    const body = {
      detail: [
        { loc: ["query", "regex"], msg: "invalid regular expression: parentheses () not balanced", type: "bad_regex" },
        { loc: ["query", "all", 0], msg: "term is empty", type: "value_error" },
        { loc: ["body"], msg: "odd", type: "t" },
        { loc: ["path", "doc_id"], msg: "p", type: "uuid_parsing" },
      ],
    };
    expect(describeError(api(422, body), true)).toEqual({
      kind: "bad_query",
      fields: [
        { field: "regex", type: "bad_regex", message: "invalid regular expression: parentheses () not balanced" },
        { field: "all", type: "value_error", message: "term is empty" },
        { field: "", type: "t", message: "odd" },
        { field: "", type: "uuid_parsing", message: "p" },
      ],
    });
  });

  it("does not take a 422 without FastAPI's shape for a field error", () => {
    expect(describeError(api(422, { detail: "x" }), true)).toEqual({ kind: "unknown", status: 422 });
    expect(describeError(api(422, null), true)).toEqual({ kind: "unknown", status: 422 });
    expect(describeError(api(422, { detail: [] }), true)).toEqual({ kind: "unknown", status: 422 });
  });

  it("tells the two 503s apart by type, never by detail text", () => {
    expect(describeError(api(503, { detail: "?", type: "database_unavailable" }), true)).toEqual({ kind: "database" });
    expect(describeError(api(503, { detail: "?", type: "search_timeout" }), true)).toEqual({ kind: "timeout" });
    expect(describeError(api(503, { detail: "?", type: "semantic_unavailable" }), true)).toEqual({
      kind: "semantic_unavailable",
    });
    expect(describeError(api(503, { detail: "search_timeout" }), true)).toEqual({ kind: "unknown", status: 503 });
    expect(describeError(api(503, null), true)).toEqual({ kind: "unknown", status: 503 });
  });

  it("is rate limited on a 429 with its type (DESIGN 11.3), unknown otherwise", () => {
    expect(describeError(api(429, { detail: "?", type: "rate_limited" }), true)).toEqual({ kind: "rate_limited" });
    expect(describeError(api(429, { detail: "rate_limited" }), true)).toEqual({ kind: "unknown", status: 429 });
    expect(describeError(api(503, { detail: "?", type: "rate_limited" }), true)).toEqual({ kind: "unknown", status: 503 });
    expect(canRetry({ kind: "rate_limited" })).toBe(true);
  });

  it("is not found on 404, and on 422 where an id was asked for", () => {
    expect(describeError(api(404, { detail: "Not Found" }), true)).toEqual({ kind: "not_found" });
    expect(describeError(api(422, { detail: [{ loc: ["path", "doc_id"], msg: "m", type: "uuid_parsing" }] }), true, true)).toEqual({
      kind: "not_found",
    });
  });

  it("splits a failed request into offline and unreachable", () => {
    expect(describeError(new NetworkError("x"), false)).toEqual({ kind: "offline" });
    expect(describeError(new NetworkError("x"), true)).toEqual({ kind: "unreachable" });
  });

  it("keeps the status of anything else", () => {
    expect(describeError(api(500, null), true)).toEqual({ kind: "unknown", status: 500 });
    expect(describeError(new Error("bug"), true)).toEqual({ kind: "unknown", status: null });
  });
});

describe("canRetry", () => {
  it("offers a retry only where the same call can succeed", () => {
    expect(canRetry({ kind: "database" })).toBe(true);
    expect(canRetry({ kind: "unreachable" })).toBe(true);
    expect(canRetry({ kind: "unknown", status: 500 })).toBe(true);
    expect(canRetry({ kind: "timeout" })).toBe(false);
    expect(canRetry({ kind: "not_found" })).toBe(false);
    expect(canRetry({ kind: "bad_query", fields: [] })).toBe(false);
    expect(canRetry({ kind: "offline" })).toBe(false);
    expect(canRetry({ kind: "semantic_unavailable" })).toBe(false);
  });
});

describe("describeCheckError (DESIGN 10.1, 3-4 details)", () => {
  const agent = (status: number, type: string, attempts?: number) =>
    new ApiError(status, attempts === undefined ? { detail: "x", type } : { detail: "x", type, attempts }, "m");

  it("maps each body type to its kind, by type and not by status", () => {
    const cases: [number, string, string][] = [
      [401, "missing_key", "key_refused"],
      [401, "provider_auth", "key_refused"],
      [402, "provider_balance", "balance"],
      [429, "rate_limited", "rate_limited"],
      [429, "provider_rate_limited", "provider_rate_limited"],
      [503, "agent_busy", "agent_busy"],
      [503, "agent_unavailable", "agent_unavailable"],
      [503, "database_unavailable", "database"],
      [504, "provider_timeout", "provider_timeout"],
      [502, "bad_model_output", "bad_model_output"],
      [502, "provider_error", "provider_error"],
    ];
    for (const [status, type, kind] of cases) {
      expect(describeCheckError(agent(status, type), true).kind, type).toBe(kind);
    }
  });

  it("carries the calls already made, and 0 when the body has none", () => {
    expect(describeCheckError(agent(502, "bad_model_output", 2), true)).toEqual({
      kind: "bad_model_output",
      attempts: 2,
      status: 502,
    });
    expect(describeCheckError(agent(401, "missing_key"), true).attempts).toBe(0);
    expect(describeCheckError(agent(401, "missing_key", -1), true).attempts).toBe(0);
  });

  it("reads a 422 as the claim's length", () => {
    expect(describeCheckError(new ApiError(422, { detail: [] }, "m"), true).kind).toBe("claim_length");
  });

  it("tells offline from unreachable", () => {
    expect(describeCheckError(new NetworkError("x"), false).kind).toBe("offline");
    expect(describeCheckError(new NetworkError("x"), true).kind).toBe("unreachable");
  });

  it("does not take an inherited name for a type", () => {
    expect(describeCheckError(agent(500, "constructor"), true)).toEqual({
      kind: "unknown",
      attempts: 0,
      status: 500,
    });
    expect(describeCheckError(new Error("x"), true).kind).toBe("unknown");
  });
});
