import { describe, expect, it } from "vitest";
import { degreesForMinutes, formatDate, formatKm, lineName, percentileSentence } from "./format";

describe("format", () => {
  it("names lines in plain language", () => {
    expect(lineName("sun", "MC")).toBe("Sun midheaven");
    expect(lineName("venus", "DC")).toBe("Venus setting");
  });
  it("formats distances", () => {
    expect(formatKm(4.26)).toBe("4.3 km");
    expect(formatKm(1042.4)).toBe("1,042 km");
  });
  it("describes percentiles in words", () => {
    expect(percentileSentence(96.4)).toBe("Stronger than 96% of reference cities");
    expect(percentileSentence(0.2)).toBe("Weaker than nearly every reference city");
  });
  it("formats dates without timezone drift", () => {
    expect(formatDate("2000-11-04")).toBe("4 November 2000");
  });
  it("converts birth-time minutes into degrees of longitude", () => {
    expect(degreesForMinutes(60)).toBe(15);
    expect(degreesForMinutes(30)).toBe(7.5);
  });
});
