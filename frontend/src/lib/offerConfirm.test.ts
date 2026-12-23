import { describe, expect, it } from "vitest";
import type { ClubFinance } from "../types/api";
import { needsApprover, offerConfirmDetails, offerCost, type OfferTerms } from "./offerConfirm";

const finance = { transfer_remaining: "298000000.00", approval_threshold: "20000000" } as unknown as ClubFinance;
const terms = (over: object = {}) => ({ deal_type: "PERMANENT", fee_amount: "22000000.00", clauses: [], instalments: [], add_ons: {}, ...over }) as unknown as OfferTerms;
const row = (rows: { label: string; value: string }[], label: string) => rows.find((r) => r.label === label)?.value;

describe("offerConfirmDetails", () => {
  const base = { player: "Marcus Webb", other: "Ashfield United", finance };

  it("a new offer: who, how much, how it's paid and what it leaves", () => {
    expect(offerConfirmDetails({ ...base, side: "buyer", terms: terms() })).toEqual([
      { label: "Player", value: "Marcus Webb" },
      { label: "From", value: "Ashfield United" },
      { label: "Fee", value: "£22,000,000" },
      { label: "Payment", value: "In full on completion" },
      { label: "Budget left", value: "£298M → £276M" },
    ]);
  });

  it("counts only what an answered offer doesn't already hold", () => {
    const at = (fee: number) => row(offerConfirmDetails({ ...base, side: "buyer", held: 22_000_000, terms: terms({ fee_amount: fee }) }), "Budget left");
    expect(at(28_000_000)).toBe("£298M → £292M");
    expect(at(22_000_000)).toBe("£298M, no change");
    expect(at(20_000_000)).toBe("£298M → £300M");
    expect(at(400_000_000)).toBe("£298M → -£80M (over budget)");
  });

  it("shows instalments, add-ons (held too) and a sell-on", () => {
    const rows = offerConfirmDetails({ ...base, side: "buyer", terms: terms({
      instalments: [{ due_date: "2028-07-01", amount: "12000000" }, { due_date: "2027-07-01", amount: "10000000" }],
      clauses: [{ clause_type: "GOALS", trigger_description: "20 goals", amount: "3000000", cap: null }], sell_on_pct: "0.1500",
    }) });
    expect(row(rows, "Payment")).toBe("2 payments, from £10,000,000 on 1 Jul 2027");
    expect(row(rows, "Add-ons")).toBe("Up to £3,000,000 more");
    expect(row(rows, "Sell-on")).toBe("15% of a future fee");
    expect(row(rows, "Budget left")).toBe("£298M → £273M");
  });

  it("the seller is told what arrives and when", () => {
    expect(row(offerConfirmDetails({ ...base, side: "seller", terms: terms() }), "To")).toBe("Ashfield United");
    expect(row(offerConfirmDetails({ ...base, side: "seller", terms: terms() }), "Your budget")).toBe("+£22M on completion");
    const paid = terms({ instalments: [{ due_date: "2027-07-01", amount: 22_000_000 }] });
    expect(row(offerConfirmDetails({ ...base, side: "seller", terms: paid }), "Your budget")).toBe("+£22M as each payment is made");
  });

  it("a loan shows as a loan, with any purchase", () => {
    const rows = offerConfirmDetails({ ...base, side: "buyer", terms: terms({ deal_type: "LOAN", fee_amount: null, loan_fee: 450_000,
      loan_start: "2027-01-01", loan_end: "2027-06-30", wage_split_pct: 0.6, option_to_buy: 18_000_000, obligation_to_buy: true, obligation_conditions: "promotion" }) });
    expect(row(rows, "Loan fee")).toBe("£450,000");
    expect(row(rows, "Wage share")).toBe("60% paid by the borrowing club");
    expect(row(rows, "Purchase")).toBe("Obligation to buy at £18,000,000, if: promotion");
  });
});

describe("needsApprover", () => {
  it("is the server's rule: managers only, at the threshold, add-ons and obligations included", () => {
    expect(needsApprover("MANAGER", terms({ fee_amount: 20_000_000 }), finance)).toBe(true);
    expect(needsApprover("MANAGER", terms({ fee_amount: 19_000_000 }), finance)).toBe(false);
    expect(needsApprover("MANAGER", terms({ fee_amount: 19_000_000, clauses: [{ amount: 1_000_000 }] }), finance)).toBe(true);
    expect(needsApprover("SPORTING_DIRECTOR", terms(), finance)).toBe(false);
    expect(needsApprover("MANAGER", terms(), { ...finance, approval_threshold: null })).toBe(false);
    expect(needsApprover("MANAGER", terms({ deal_type: "LOAN", loan_fee: 1, obligation_to_buy: true, option_to_buy: 20_000_000 }), finance)).toBe(true);
  });

  it("offerCost reads a loan's fee, never fee_amount", () => {
    expect(offerCost(terms({ deal_type: "LOAN", loan_fee: 5 }))).toBe(5);
  });
});
