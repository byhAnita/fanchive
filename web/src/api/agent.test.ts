import { afterEach, describe, expect, it, vi } from "vitest";
import { postVerify } from "./agent";
import { ApiError, NetworkError } from "./failures";

const CANARY = "sk-CANARY-agent";

afterEach(() => vi.unstubAllGlobals());

describe("postVerify", () => {
  it("passes on no browser text when there is no answer: it could echo the request", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError(`refused ${CANARY}`))));
    const error = await postVerify({ claim: "c", provider: "deepseek", lang: "zh" }, CANARY).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(NetworkError);
    expect(String(error)).not.toContain(CANARY);
  });

  it("keeps the status and body of a refused call", async () => {
    const body = { detail: "x", type: "provider_auth", attempts: 1 };
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify(body), { status: 401 }))));
    const error = await postVerify({ claim: "c", provider: "deepseek", lang: "zh" }, CANARY).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(401);
    expect((error as ApiError).body).toEqual(body);
    expect(String(error)).not.toContain(CANARY);
  });
});
