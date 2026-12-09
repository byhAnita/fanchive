import { describe, expect, it } from "vitest";
import { shanghaiDate } from "./dates";

describe("shanghaiDate", () => {
  it("shows Beijing time, which is the next day for a late UTC evening", () => {
    // 2009-12-31 16:30 UTC is 2010-01-01 00:30 in Shanghai
    expect(shanghaiDate("2009-12-31T16:30:00Z", "exact")).toBe("2010-01-01 00:30");
    expect(shanghaiDate("2009-12-31T16:30:00Z", "day")).toBe("2010-01-01");
    expect(shanghaiDate("2009-12-31T16:30:00Z", "month")).toBe("2010-01");
    expect(shanghaiDate("2009-12-31T16:30:00Z", "year")).toBe("2010");
  });

  it("writes midnight as 00, not 24", () => {
    expect(shanghaiDate("2008-10-06T16:00:00Z", "exact")).toBe("2008-10-07 00:00");
  });

  it("gives nothing for an unknown precision or date", () => {
    expect(shanghaiDate("2008-10-07T12:38:00Z", "unknown")).toBeNull();
    expect(shanghaiDate("2008-10-07T12:38:00Z", "fortnight")).toBeNull();
    expect(shanghaiDate("not a date", "exact")).toBeNull();
  });
});
