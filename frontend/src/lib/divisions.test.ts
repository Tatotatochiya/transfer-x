import { describe, expect, it } from "vitest";
import { divisionsLabel, nearbyDivisions, toggleDivision } from "./divisions";

describe("divisions", () => {
  it("defaults a club to its own division and the ones either side", () => {
    expect(nearbyDivisions("premier_league")).toBe("premier_league,championship");
    expect(nearbyDivisions("championship")).toBe("premier_league,championship,league_one");
    expect(nearbyDivisions("league_two")).toBe("league_one,league_two");
    expect(nearbyDivisions("other")).toBe("");
    expect(nearbyDivisions(undefined)).toBe("");
  });

  it("toggles one division, keeping the pyramid order", () => {
    expect(toggleDivision("league_two", "premier_league")).toBe("premier_league,league_two");
    expect(toggleDivision("premier_league,league_two", "league_two")).toBe("premier_league");
    expect(toggleDivision("other", "other")).toBe("");
    expect(divisionsLabel("championship,other")).toBe("Championship, Other");
  });
});
