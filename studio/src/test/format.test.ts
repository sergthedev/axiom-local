import { formatBytes, formatNumber, fullNumber, shortHash } from "../lib/format";

describe("display formatting never changes the stored value", () => {
  it("formats numbers for display and keeps the full value available", () => {
    expect(formatNumber(0.9062145213126868, "en", 6)).toBe("0.906215");
    expect(fullNumber(0.9062145213126868)).toBe("0.9062145213126868");
    expect(formatNumber(1234567.891, "tr", 7)).toBe("1.234.568");
    expect(formatNumber(0, "en")).toBe("0");
    expect(formatNumber(null, "en")).toBe("—");
    expect(formatNumber(1.5e-7, "en", 3)).toBe("1.5e-7");
    expect(formatNumber(-0.665836, "en", 6)).toBe("-0.665836");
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
