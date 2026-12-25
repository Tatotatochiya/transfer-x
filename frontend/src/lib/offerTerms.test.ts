import { describe, expect, it } from "vitest";
import { loanStartPassed, modelReference } from "./offerTerms";

const base = {
  deal_type: "PERMANENT" as const, agreed_fee: 28_000_000, loan_fee: null, option_to_buy: null,
  obligation_to_buy: false, obligation_conditions: null,
};
const loan = { ...base, deal_type: "LOAN" as const, agreed_fee: 1_500_000, loan_fee: 1_500_000, option_to_buy: 9_000_000 };

describe("modelReference: what a deal costs in all, against the fee model", () => {
  it("is the fee for a permanent transfer", () => {
    expect(modelReference(base)).toEqual({ amount: 28_000_000, label: "Agreed fee" });
  });

  it("adds the purchase price when the club must buy him", () => {
    expect(modelReference({ ...loan, obligation_to_buy: true })).toEqual({ amount: 10_500_000, label: "Total with purchase" });
  });

  it("says so when the purchase depends on something", () => {
    expect(modelReference({ ...loan, obligation_to_buy: true, obligation_conditions: "Survival" })?.label).toBe("Total if he's bought");
  });

  it("adds figures the API sends as text", () => {
    const text = { ...loan, obligation_to_buy: true, loan_fee: "1500000.00", option_to_buy: "9000000.00" };
    expect(modelReference(text as unknown as typeof loan)?.amount).toBe(10_500_000);
  });

  it("has nothing to compare for an optional purchase, a plain loan or a free transfer", () => {
    expect(modelReference(loan)).toBeNull();
    expect(modelReference({ ...loan, option_to_buy: null })).toBeNull();
    expect(modelReference({ ...base, deal_type: "FREE_TRANSFER", agreed_fee: 0 })).toBeNull();
    expect(modelReference({ ...base, deal_type: "PRE_CONTRACT", agreed_fee: 0 })).toBeNull();
  });
});

describe("loanStartPassed", () => {
  const now = new Date(2026, 11, 25, 9);
  const d = (loan_start: string | null, status = "IN_PROGRESS") =>
    loanStartPassed({ deal_type: "LOAN", status: status as "IN_PROGRESS", loan_start }, now);

  it("is true from the day after, while the deal is open", () => {
    expect(d("2026-10-05")).toBe(true);
    expect(d("2026-10-05", "PENDING_COMPLETION")).toBe(true);
    expect(d("2026-12-25")).toBe(false);
    expect(d("2027-01-01")).toBe(false);
  });

  it("is false once the deal is over, or with no date", () => {
    expect(d("2026-10-05", "COMPLETED")).toBe(false);
    expect(d("2026-10-05", "COLLAPSED")).toBe(false);
    expect(d(null)).toBe(false);
  });
});
