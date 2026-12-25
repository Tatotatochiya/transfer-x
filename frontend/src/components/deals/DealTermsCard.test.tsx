import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import DealTermsCard from "./DealTermsCard";
import type { Deal } from "../../types/api";

vi.mock("../../context/ConfirmContext", () => ({ useConfirm: () => vi.fn() }));

const loan = (over: Partial<Deal> = {}) => ({
  id: "d", status: "IN_PROGRESS", deal_type: "LOAN", agreed_fee: 1_500_000, loan_fee: 1_500_000, option_to_buy: 9_000_000,
  obligation_to_buy: true, obligation_conditions: null, loan_start: "2036-10-05", loan_end: "2037-10-06",
  agreed_wage_weekly: 52_000, wage_split_pct: 1, recall_allowed: false, instalments: [], clauses: [], personal_terms: null,
  medical_check: null, sell_on_pct: null, signing_bonus: null, agent_commission_pct: null, agent_commission_amount: null,
  buyer_club: { name: "Fulham" }, seller_club: { name: "Chelsea" }, player: { name: "A. Garnacho" }, ...over,
}) as unknown as Deal;

const show = (deal: Deal, side: "buyer" | "seller" | null = "seller") => renderWithProviders(
  <DealTermsCard deal={deal} side={side} isPlayer={false} isBuyer={side === "buyer"} fairValue={null}
    canRecordMedical={false} onRecordMedical={vi.fn()} scheduleOpen={false} onToggleSchedule={vi.fn()} />);
const card = (name: string) => screen.getByRole("region", { name });

describe("DealTermsCard", () => {
  it("puts a loan in two cards: the money, and the terms", () => {
    show(loan());
    expect(card("What Chelsea get")).toHaveTextContent("Loan fee£1.5MFulham must then buy him for£9MTotal£10.5M");
    expect(card("Loan terms")).toHaveTextContent("Fulham pay his wagesAll £52,000 a weekEarly recallNot allowed");
    expect(screen.queryByRole("region", { name: "Player and agent" })).not.toBeInTheDocument();
  });

  it("says a shared wage in pounds, and to the buying club as its own", () => {
    show(loan({ wage_split_pct: 0.5 }), "buyer");
    expect(card("Loan terms")).toHaveTextContent("You pay his wages£26,000 of £52,000 a week");
    expect(card("What you pay")).toHaveTextContent("You must then buy him for");
  });

  it("keeps the condition with the purchase", () => {
    show(loan({ obligation_conditions: "Fulham stay up" }), null);
    expect(card("What Fulham pay")).toHaveTextContent("Only if: Fulham stay upTotal if he’s bought£10.5M".replace("upTotal", "up£9MTotal"));
  });

  it("writes an agreed fee in full unless the short form is exact", () => {
    show(loan({ deal_type: "PERMANENT", agreed_fee: 12_345_678, option_to_buy: null, sell_on_pct: 0.1 }));
    expect(card("What Chelsea get")).toHaveTextContent("Fee£12,345,678");
    expect(card("Deal terms")).toHaveTextContent("PaymentOn completionSell-on10.0% of the next sale");
  });

  it("drops the note about changing terms once the deal is over", () => {
    show(loan({ status: "COMPLETED" }));
    expect(screen.queryByText(/These terms are fixed/)).not.toBeInTheDocument();
  });
});
