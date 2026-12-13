import { describe, expect, it } from "vitest";
import type { ModelOut } from "../api/agent";
import { CLAIM_MAX, codePoints, costRatio, formatCost, seconds } from "./cost";

const FLASH: ModelOut = {
  id: "deepseek-flash",
  default: true,
  input_per_million: 0.15,
  cached_input_per_million: 0.003,
  output_per_million: 0.6,
};
const PRO: ModelOut = {
  id: "deepseek-v4-pro",
  default: false,
  input_per_million: 0.66,
  cached_input_per_million: 0.022,
  output_per_million: 1.98,
};

describe("codePoints", () => {
  it("counts code points as the API does, not UTF-16 units", () => {
    expect(codePoints("\u{1F350}\u{1F350}")).toBe(2); // two pears, four UTF-16 units
    expect(codePoints("abc")).toBe(3);
    expect(CLAIM_MAX).toBe(300);
  });
});

describe("costRatio", () => {
  it("is the typical check's cost on one model over the default's, rounded (the price table's 4x)", () => {
    expect(costRatio(PRO, FLASH)).toBe(4);
    expect(costRatio(FLASH, FLASH)).toBe(1);
  });

  it("weighs output tokens too, not only the input price", () => {
    const outputHeavy = { ...FLASH, output_per_million: 60 };
    expect(costRatio(outputHeavy, FLASH)).toBe(23);
  });

  it("is unknown when the reference costs nothing", () => {
    const free = { ...FLASH, input_per_million: 0, output_per_million: 0 };
    expect(costRatio(PRO, free)).toBeNull();
  });
});

describe("formatCost", () => {
  it("shows two significant digits in dollars", () => {
    expect(formatCost(0.000168)).toBe("$0.00017");
    expect(formatCost(0.0003)).toBe("$0.00030");
    expect(formatCost(0)).toBe("$0");
    expect(formatCost(0.0123)).toBe("$0.012");
  });

  it("is null for an unknown cost, never $0", () => {
    expect(formatCost(null)).toBeNull();
    expect(formatCost(undefined)).toBeNull();
    expect(formatCost(Number.NaN)).toBeNull();
    expect(formatCost(-1)).toBeNull();
  });

  it("never falls into exponent notation", () => {
    expect(formatCost(1e-9)).toBe("< $0.000001");
  });
});

describe("seconds", () => {
  it("shows one decimal", () => {
    expect(seconds(1069)).toBe("1.1");
    expect(seconds(40)).toBe("0.0");
  });
});
