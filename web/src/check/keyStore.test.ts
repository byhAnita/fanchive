import { beforeEach, describe, expect, it } from "vitest";
import { forgetAllKeysInMemory, forgetKey, loadKey, saveKey, storageKey } from "./keyStore";

const P = "deepseek";

beforeEach(() => forgetAllKeysInMemory());

describe("keyStore (DESIGN 10.1, 3-4 details)", () => {
  it("keeps a key for this tab without writing it to storage", () => {
    saveKey(P, "sk-one", false);
    expect(loadKey(P)).toEqual({ key: "sk-one", remembered: false });
    expect(window.localStorage.length).toBe(0);
  });

  it("writes it under fanchive.key.<provider> only when remembered", () => {
    expect(storageKey(P)).toBe("fanchive.key.deepseek");
    saveKey(P, "sk-one", true);
    expect(window.localStorage.getItem("fanchive.key.deepseek")).toBe("sk-one");
    forgetAllKeysInMemory(); // a reload
    expect(loadKey(P)).toEqual({ key: "sk-one", remembered: true });
  });

  it("deletes the stored key at once when remembering is turned off", () => {
    saveKey(P, "sk-one", true);
    saveKey(P, "sk-one", false);
    expect(window.localStorage.getItem(storageKey(P))).toBeNull();
    expect(loadKey(P)).toEqual({ key: "sk-one", remembered: false });
  });

  it("forgets both copies", () => {
    saveKey(P, "sk-one", true);
    forgetKey(P);
    expect(window.localStorage.getItem(storageKey(P))).toBeNull();
    expect(loadKey(P)).toEqual({ key: "", remembered: false });
  });

  it("keeps one key per provider", () => {
    saveKey(P, "sk-one", true);
    saveKey("other", "sk-two", false);
    expect(loadKey(P).key).toBe("sk-one");
    expect(loadKey("other").key).toBe("sk-two");
    expect(window.localStorage.getItem(storageKey("other"))).toBeNull();
  });
});
