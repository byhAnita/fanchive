import { describe, expect, it } from "vitest";
import raw from "./generated/pack.json";
import { PACK, checkPack, factValue } from "./pack";

describe("checkPack", () => {
  it("accepts the generated pack", () => {
    expect(PACK.profile.facts).toHaveLength(raw.profile.facts.length);
  });

  it("refuses a fact with an unknown shown_on", () => {
    const facts = raw.profile.facts.map((f, i) => (i === 0 ? { ...f, shown_on: "footer" } : f));
    expect(() => checkPack({ ...raw, profile: { ...raw.profile, facts } })).toThrow(/shown_on/);
  });

  it("refuses a fact naming a source the pack does not list", () => {
    const facts = raw.profile.facts.map((f, i) => (i === 0 ? { ...f, source: "zz" } : f));
    expect(() => checkPack({ ...raw, profile: { ...raw.profile, facts } })).toThrow(/source/);
  });
});

describe("factValue", () => {
  const fact = PACK.profile.facts[0]!;

  it("uses English where the pack gives it and zh where it does not", () => {
    expect(factValue({ ...fact, value: { zh: "a", en: "b" } }, "en")).toBe("b");
    expect(factValue({ ...fact, value: { zh: "a", en: null } }, "en")).toBe("a");
    expect(factValue({ ...fact, value: { zh: "a", en: "b" } }, "zh")).toBe("a");
  });
});
