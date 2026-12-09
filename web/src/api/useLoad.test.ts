import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useLoad } from "./useLoad";

describe("useLoad", () => {
  it("never shows an answer for an older key, even when it arrives last", async () => {
    const pending = new Map<string, (value: string) => void>();
    const { result, rerender } = renderHook(({ key }) => useLoad(() => new Promise<string>((resolve) => pending.set(key, resolve)), key), {
      initialProps: { key: "2007" },
    });
    rerender({ key: "2008" });
    await act(async () => {
      pending.get("2007")!("posts of 2007");
      await Promise.resolve();
    });
    expect(result.current.state).toEqual({ status: "loading" });
    await act(async () => {
      pending.get("2008")!("posts of 2008");
      await Promise.resolve();
    });
    expect(result.current.state).toEqual({ status: "ok", data: "posts of 2008" });
  });
});
