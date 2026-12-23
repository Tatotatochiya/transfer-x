import type { ClubFinance, Offer } from "../types/api";
import type { ConfirmDetail } from "../context/ConfirmContext";
import { isLoan, loanPeriod, offerHeadline, purchaseClause, wageSharePct } from "./offerTerms";
import { formatCompactCurrency, formatCurrency, formatDate } from "./utils";

/** The terms being sent or accepted: an offer, or a draft in its field names. */
export type OfferTerms = Partial<Pick<Offer,
  "deal_type" | "fee_amount" | "loan_fee" | "add_ons" | "instalments" | "clauses" | "sell_on_pct" | "loan_start" | "loan_end"
  | "wage_split_pct" | "option_to_buy" | "obligation_to_buy" | "obligation_conditions" | "recall_allowed">>;

const clausesTotal = (t: OfferTerms) => (t.clauses ?? []).reduce((sum, c) => sum + (Number(c.amount) || 0), 0);

/** What the add-ons would cost if every one fell due (with the free-form
 *  `add_ons` older offers carry, which the server reserves too). */
export function addOnsTotal(t: OfferTerms): number {
  return clausesTotal(t) + Object.values(t.add_ons ?? {}).reduce<number>((sum, v) => sum + (typeof v === "number" ? v : 0), 0);
}

/** What an offer holds of the buying club's transfer budget: the fee and its
 *  add-ons, as the server reserves them. A loan's is its loan fee. */
export function offerCost(t: OfferTerms): number {
  return (Number(isLoan(t) ? t.loan_fee : t.fee_amount) || 0) + addOnsTotal(t);
}

/** "3 payments, from £10,000,000 on 1 Jul 2027", or the whole fee at once. */
function payment(t: OfferTerms): string {
  const rows = [...(t.instalments ?? [])].sort((a, b) => a.due_date.localeCompare(b.due_date));
  if (rows.length === 0) return "In full on completion";
  return `${rows.length} payment${rows.length === 1 ? "" : "s"}, from ${formatCurrency(Number(rows[0].amount))} on ${formatDate(rows[0].due_date)}`;
}

function budget(t: OfferTerms, side: "buyer" | "seller", finance: ClubFinance, held: number): string {
  if (side === "seller") {
    const fee = Number(isLoan(t) ? t.loan_fee : t.fee_amount) || 0;
    return `+${formatCompactCurrency(fee)} ${t.instalments?.length ? "as each payment is made" : "on completion"}`;
  }
  const free = Number(finance.transfer_remaining);
  const more = offerCost(t) - held;
  if (more === 0) return `${formatCompactCurrency(free)}, no change`;
  return `${formatCompactCurrency(free)} → ${formatCompactCurrency(free - more)}${more > free ? " (over budget)" : ""}`;
}

/**
 * What a club is about to commit to, for the confirmation before an offer or
 * a counter goes out or one is accepted (review R-06): the player, the other
 * club, the money, how it's paid and what it does to the budget.
 */
export function offerConfirmDetails({ terms, player, other, side, finance, held = 0 }: {
  terms: OfferTerms;
  player: string;
  /** The other club, as this viewer may name it. */
  other: string;
  side: "buyer" | "seller";
  finance?: ClubFinance | null;
  /** What this offer already holds of the buyer's budget. */
  held?: number;
}): ConfirmDetail[] {
  const rows: ConfirmDetail[] = [
    { label: "Player", value: player },
    { label: side === "buyer" ? "From" : "To", value: other },
  ];
  if (isLoan(terms)) {
    const t = terms as Offer;
    rows.push({ label: "Loan", value: loanPeriod(t) });
    rows.push({ label: "Loan fee", value: Number(t.loan_fee) > 0 ? formatCurrency(Number(t.loan_fee)) : "None" });
    rows.push({ label: "Wage share", value: `${wageSharePct(t)}% paid by the borrowing club` });
    const purchase = purchaseClause(t);
    if (purchase) rows.push({ label: "Purchase", value: t.obligation_to_buy && t.obligation_conditions ? `${purchase}, if: ${t.obligation_conditions}` : purchase });
  } else {
    rows.push({ label: "Fee", value: offerHeadline(terms as Offer) });
    if (Number(terms.fee_amount) > 0) rows.push({ label: "Payment", value: payment(terms) });
    if (addOnsTotal(terms) > 0) rows.push({ label: "Add-ons", value: `Up to ${formatCurrency(addOnsTotal(terms))} more` });
    if (terms.sell_on_pct) rows.push({ label: "Sell-on", value: `${Math.round(Number(terms.sell_on_pct) * 1000) / 10}% of a future fee` });
  }
  const money = Number(isLoan(terms) ? terms.loan_fee : terms.fee_amount) > 0 || offerCost(terms) !== held;
  if (finance && money) rows.push({ label: side === "buyer" ? "Budget left" : "Your budget", value: budget(terms, side, finance, held) });
  return rows;
}

/** Whether this goes to the viewer's own approver first: a manager at or over
 *  the club's threshold (the server's rule, approvals/service.approval_required). */
export function needsApprover(role: string | null | undefined, terms: OfferTerms, finance: ClubFinance | null | undefined): boolean {
  if (role !== "MANAGER" || finance?.approval_threshold == null) return false;
  // An obligation is a sale agreed now, so it counts with the loan fee.
  const amount = isLoan(terms)
    ? (Number(terms.loan_fee) || 0) + (terms.obligation_to_buy ? Number(terms.option_to_buy) || 0 : 0)
    : (Number(terms.fee_amount) || 0) + clausesTotal(terms);
  return amount >= Number(finance.approval_threshold);
}
