import { describe, expect, it } from "vitest";
import { isVendor, VENDOR_SERIES, VENDORS, vendorVar } from "./vendors";

describe("vendor colors", () => {
  it("gives the five vendors five different series colors", () => {
    const used = VENDORS.map((v) => VENDOR_SERIES[v]);
    expect(new Set(used).size).toBe(5);
  });

  it("never uses the pink/magenta series (4), which reads as red or purple", () => {
    expect(VENDORS.map((v) => VENDOR_SERIES[v])).not.toContain(4);
  });

  it("maps a vendor to its CSS series variable", () => {
    expect(vendorVar("openai")).toBe(`var(--c-series-${VENDOR_SERIES.openai})`);
  });

  it("recognises only the five vendor keys", () => {
    expect(isVendor("meta")).toBe(true);
    expect(isVendor("Meta")).toBe(false);
    expect(isVendor("google-deepmind")).toBe(false);
    expect(isVendor(undefined)).toBe(false);
  });
});
