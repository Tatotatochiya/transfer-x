import type { Deal, Offer, OrderBookEntry } from "../types/api";
import { formatCurrency, formatDate } from "./utils";

/**
 * How an offer's terms read to either club. A loan's money is `loan_fee`, never
 * `fee_amount`, so a surface reading `fee_amount` alone shows a loan as having
 * no terms at all — which is how the seller's pages presented every loan until
 * these helpers existed. Read an offer's money through here, not the raw field.
 */

type Money = number | string | null | undefined;
type OfferMoney = { deal_type?: string | null; fee_amount: Money; loan_fee?: Money };

const num = (v: Money): number | null => (v == null ? null : Number(v));

export function isLoan(o: { deal_type?: string | null }): boolean {
  return o.deal_type === "LOAN";
}

/**
 * The one figure a list row shows. Never "TBD": a missing fee is a deliberate
 * term (the offer form makes "no fee" an explicit choice), not an open question.
 * Full figures by default (terms, forms, order books where bids sit close);
 * pass formatCompact for headers, status cards and list rows.
 */
export function offerHeadline(o: OfferMoney | OrderBookEntry, format: (v: number) => string = formatCurrency): string {
  if (isLoan(o)) {
    const fee = num(o.loan_fee);
    return fee ? `${format(fee)} loan fee` : "No loan fee";
  }
  const fee = num(o.fee_amount);
  return fee != null ? format(fee) : "No fee";
}

/** Share of the player's wage the borrowing club pays, as a whole percentage. */
export function wageSharePct(o: Pick<Offer, "wage_split_pct">): number {
  const split = num(o.wage_split_pct);
  return Math.round((split ?? 1) * 100);
}

export function loanPeriod(o: Pick<Offer, "loan_start" | "loan_end">): string {
  return `${formatDate(o.loan_start)} – ${formatDate(o.loan_end)}`;
}

/** "Obligation to buy at £18,000,000", "Option to buy at …", or null. */
export function purchaseClause(
  o: Pick<Offer, "option_to_buy" | "obligation_to_buy">,
): string | null {
  const price = num(o.option_to_buy);
  if (price == null) return null;
  return `${o.obligation_to_buy ? "Obligation" : "Option"} to buy at ${formatCurrency(price)}`;
}

/**
 * What an agreed deal costs in all, to set against the fee model, and what to
 * call it. The model prices a permanent transfer, so a loan compares only when
 * the club must also buy him: loan fee plus purchase price. A loan that may end
 * with him going back, or a free transfer, has no price to compare: null.
 */
export function modelReference(
  deal: Pick<Deal, "deal_type" | "agreed_fee" | "loan_fee" | "option_to_buy" | "obligation_to_buy" | "obligation_conditions">,
): { amount: number; label: string } | null {
  if (isLoan(deal)) {
    const purchase = num(deal.option_to_buy);
    if (!deal.obligation_to_buy || purchase == null) return null;
    return {
      amount: (num(deal.loan_fee) ?? num(deal.agreed_fee) ?? 0) + purchase,
      label: deal.obligation_conditions ? "Total if he's bought" : "Total with purchase",
    };
  }
  const fee = num(deal.agreed_fee);
  return deal.deal_type === "PERMANENT" && fee ? { amount: fee, label: "Agreed fee" } : null;
}

/** A loan still being agreed whose start date is already behind us. */
export function loanStartPassed(
  deal: Pick<Deal, "deal_type" | "status" | "loan_start">, now: Date = new Date(),
): boolean {
  if (!isLoan(deal) || !deal.loan_start || (deal.status !== "IN_PROGRESS" && deal.status !== "PENDING_COMPLETION")) return false;
  const today = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
  return deal.loan_start.slice(0, 10) < today;
}
