import { formatBytes, formatNumber, fullNumber, shortHash, withTypographicMinus } from "../lib/format";

describe("display formatting never changes the stored value", () => {
  it("formats numbers for display and keeps the full value available", () => {
    expect(formatNumber(0.9062145213126868, "en", 6)).toBe("0.906215");
    expect(fullNumber(0.9062145213126868)).toBe("0.9062145213126868");
    expect(formatNumber(1234567.891, "tr", 7)).toBe("1.234.568");
    expect(formatNumber(0, "en")).toBe("0");
    expect(formatNumber(null, "en")).toBe("—");
    expect(formatNumber(1.5e-7, "en", 3)).toBe("1.5e-7");
    expect(formatNumber(-0.665836, "en", 6)).toBe("\u2212" + "0.665836"); // typographic minus on screen ...
    expect(fullNumber(-0.665836)).toBe("-0.665836"); // ... exact, machine-readable text stays ASCII
  });
  it("writes a negative value with U+2212 in both languages and leaves everything else alone", () => {
    expect(formatNumber(-1234.5, "en", 6)).toBe("\u22121,234.5");
    expect(formatNumber(-1234.5, "tr", 6)).toBe("\u22121.234,5");
    expect(formatNumber(1234.5, "en", 6)).toBe("1,234.5"); // positive values carry no sign
    expect(formatNumber(-1.5e-7, "en", 3)).toBe("\u22121.5e-7"); // the sign of the mantissa only; the exponent keeps its ASCII minus
    expect(formatNumber(-2.5e12, "tr", 3)).toBe("\u22122.5e+12");
    expect(formatNumber(-0, "en")).toBe("0"); // negative zero is never shown as "-0"
    expect(formatNumber(Number.NaN, "en")).toBe("NaN");
  });
  it("changes only a leading sign: hyphens in identifiers, ranges, hashes and dates are untouched", () => {
    expect(withTypographicMinus("-3")).toBe("\u22123");
    for (const text of ["gdp-growth", "2020-2024", "a-b-c", "12-05-2026", "0123-abcd", "e-5", " -3"]) expect(withTypographicMinus(text)).toBe(text);
  });
  it("shortens hashes without losing the ends", () => {
    const h = "0123456789abcdef".repeat(4);
    expect(shortHash(h)).toBe("0123456789…cdef".replace("cdef", h.slice(-6)));
    expect(shortHash("abc")).toBe("abc");
  });
  it("formats byte sizes", () => {
    expect(formatBytes(900, "en")).toBe("900 B");
    expect(formatBytes(6040, "en")).toBe("5.9 KB");
  });
});
