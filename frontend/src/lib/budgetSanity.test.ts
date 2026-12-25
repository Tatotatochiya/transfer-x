import { describe, expect, it } from "vitest";
import { wageBudgetWarning, weeklyFromYearly, yearlyFromWeekly } from "./budgetSanity";

describe("wage budgets", () => {
  it("turns a year into weeks and back", () => {
    expect(weeklyFromYearly("46800000")).toBe(900_000);
    expect(yearlyFromWeekly(900_000)).toBe(46_800_000);
    expect(weeklyFromYearly("")).toBe(0);
    expect(yearlyFromWeekly(weeklyFromYearly("120000000"))).toBe(120_000_000);
  });

  it("is quiet for a real budget", () => {
    expect(wageBudgetWarning(3_500_000)).toBeNull();
    expect(wageBudgetWarning(3_500_000, 2_700_000)).toBeNull();
    expect(wageBudgetWarning(0, 100_000)).toBeNull();
    expect(wageBudgetWarning(NaN)).toBeNull();
  });

  it("asks about a yearly figure stored as a weekly one", () => {
    expect(wageBudgetWarning(230_000_000, 4_000_000)).toBe(
      "£230M a week is £12B a year. The biggest Premier League wage bills are about £4M a week.");
  });

  it("asks about a budget far above the club's own wages", () => {
    expect(wageBudgetWarning(2_000_000, 100_000)).toBe("£2M a week is 20 times the club's wages now, £100K a week.");
    expect(wageBudgetWarning(500_000, 100_000, 10)).toBeNull();
  });
});
