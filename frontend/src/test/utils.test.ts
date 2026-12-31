import { cn, fmtDate, pct, shortId } from "@/lib/utils";

describe("frontend utilities", () => {
  it("merges Tailwind classes deterministically", () => {
    expect(cn("px-2", "px-4", false && "hidden")).toBe("px-4");
  });

  it("formats percentages and missing values", () => {
    expect(pct(0.1234, 1)).toBe("12.3%");
    expect(pct(null)).toBe("–");
    expect(pct(undefined)).toBe("–");
  });

  it("formats dates and short identifiers safely", () => {
    expect(fmtDate()).toBe("–");
    expect(fmtDate("2026-01-02T00:00:00Z")).not.toBe("–");
    expect(shortId("abcdefgh")).toBe("abcdefgh");
    expect(shortId("abcd")).toBe("abcd");
    expect(shortId()).toBe("");
  });
});
