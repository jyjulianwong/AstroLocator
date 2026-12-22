import { describe, expect, it } from "vitest";
import { buildReport } from "./report";
import type { BirthInput, Objective, RankedCity } from "./types";

const profile: BirthInput = {
  birth_date: "2000-11-04",
  birth_time: "17:03:00",
  place_name: "Singapore",
  latitude: 1.28,
  longitude: 103.85,
  time_accuracy: "exact",
};
const empty: Record<Objective, RankedCity[]> = { career: [], love: [], home: [], growth: [] };

describe("buildReport", () => {
  it("carries the name whether or not birth details are included", () => {
    expect(buildReport(empty, profile, false, "Sam").name).toBe("Sam");
    expect(buildReport(empty, profile, false).name).toBe("");
  });

  it("leaves birth details out unless asked", () => {
    const report = buildReport(empty, profile, false);
    expect(report.birth).toBeNull();
    expect(JSON.stringify(report)).not.toMatch(/Singapore|2000|17:03/);
    expect(buildReport(empty, profile, true).birth).toBe("Born 4 November 2000 at 17:03 in Singapore");
  });
});
