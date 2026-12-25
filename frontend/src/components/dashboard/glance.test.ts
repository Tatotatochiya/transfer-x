import { describe, expect, it } from "vitest";
import { glanceFigures } from "./glance";
import { squadSummary } from "./squadSummary";
import type { ClubFinance, ExpiringContractItem } from "../../types/api";

const finance = {
  transfer_budget_total: 260_000_000, transfer_remaining: 232_500_000,
  wage_budget_total_weekly: 1_000_000, wage_remaining_weekly: 50_000,
} as ClubFinance;
const squad = (gk: number) => squadSummary([
  ...Array.from({ length: gk }, () => ({ age: 25, position: "GK" })),
  ...Array.from({ length: 4 }, () => ({ age: 25, position: "DEF" })),
  ...Array.from({ length: 4 }, () => ({ age: 25, position: "MID" })),
  ...Array.from({ length: 3 }, () => ({ age: 25, position: "FWD" })),
], []);
const contract = (id: string, name: string, days: number): ExpiringContractItem =>
  ({ player_id: id, player_name: name, position: null, end_date: "", days_remaining: days });

describe("glanceFigures", () => {
  it("shows money free of its total, and warns under 10% left", () => {
    const [budget, wages] = glanceFigures(finance, squad(2), [], new Set());
    expect([budget.value, budget.sub, budget.warn, budget.to]).toEqual(["£232.5M", "of £260M", false, "/club/finance"]);
    expect([wages.value, wages.sub, wages.warn]).toEqual(["£50K", "Only 5% left", true]);
  });

  it("says what the squad needs", () => {
    expect(glanceFigures(finance, squad(2), [], new Set())[2]).toMatchObject({ value: "13", sub: "average age 25", warn: false });
    expect(glanceFigures(finance, squad(1), [], new Set())[2]).toMatchObject({ value: "12", sub: "Need 1 GK", warn: true });
  });

  it("names the soonest unlisted contract within 60 days, with how many more", () => {
    const expiring = [contract("a", "J. Jorginho", 45), contract("b", "T. Partey", 30), contract("c", "K. Tierney", 120),
      contract("d", "Listed Man", 10)];
    const figure = glanceFigures(finance, squad(2), expiring, new Set(["d"]))[3];
    expect(figure).toMatchObject({ value: "4", sub: "T. Partey in 30 days · +1 more", warn: true, to: "/club" });
  });

  it("says None with no contracts ending, and — without finance", () => {
    const figures = glanceFigures(null, squad(2), [], new Set());
    expect(figures[3]).toMatchObject({ value: "None", sub: "in the next 6 months" });
    expect(figures[0]).toMatchObject({ value: "—", sub: "Set budgets", to: "/club/finance" });
    const nonAdmin = glanceFigures(null, squad(2), [], new Set(), false);
    expect(nonAdmin[0]).toMatchObject({ value: "—", sub: "No budget set", to: "/club/finance" });
  });

  it("doesn't say None when most of the squad has no end date", () => {
    const contracts = (missing: number, expiring: ExpiringContractItem[] = []) =>
      glanceFigures(finance, squad(2), expiring, new Set(["a"]), true, missing)[3];
    expect(contracts(11)).toMatchObject({ value: "Not known", sub: "11 contracts missing" });
    expect(contracts(6)).toMatchObject({ value: "None", sub: "in the next 6 months" }); // under half of 13
    // One we do know about still counts, with the gap beside it.
    expect(contracts(11, [contract("a", "Listed Man", 100)])).toMatchObject({ value: "1", sub: "11 contracts missing" });
  });
});
