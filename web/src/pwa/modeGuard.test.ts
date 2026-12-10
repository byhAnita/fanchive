// A deployed build is API mode or static mode, never both (DESIGN 11.2).
import type { ResolvedConfig } from "vite";
import { describe, expect, it } from "vitest";
import { modeGuard } from "../../vite.config";

function resolve(env: Record<string, string>) {
  const hook = modeGuard().configResolved as (config: ResolvedConfig) => void;
  return () => hook({ env } as unknown as ResolvedConfig);
}

describe("modeGuard", () => {
  it("refuses a build with both modes set", () => {
    expect(resolve({ VITE_API_BASE: "https://api.example", VITE_STATIC_DATA: "archive.json" })).toThrow(
      "not both",
    );
  });

  it.each([{}, { VITE_API_BASE: "https://api.example" }, { VITE_STATIC_DATA: "archive.json" }])(
    "builds with one mode or with neither (local proxy): %o",
    (env) => {
      expect(resolve(env)).not.toThrow();
    },
  );
});
