import { describe, expect, it, vi } from "vitest";
import { ApiError, NetworkError, getJson } from "./client";

describe("getJson", () => {
  it("keeps the status and parsed body of an error answer", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response('{"type":"t"}', { status: 503 }))));
    const error = await getJson("/api/x").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(503);
    expect((error as ApiError).body).toEqual({ type: "t" });
  });

  it("calls a request with no answer a network error", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))));
    await expect(getJson("/api/x")).rejects.toBeInstanceOf(NetworkError);
  });

  it("passes an abort through as an abort, not as a network error", async () => {
    const controller = new AbortController();
    controller.abort();
    const abort = new DOMException("aborted", "AbortError");
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(abort)));
    await expect(getJson("/api/x", controller.signal)).rejects.toBe(abort);
  });
});
