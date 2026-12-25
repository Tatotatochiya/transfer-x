import { useEffect, useState, type ReactNode } from "react";
import { SEGMENT_ON } from "../ui/selected";
import type { ClubFinance } from "../../types/api";
import { formatCompactCurrency, formatWage } from "../../lib/utils";

/**
 * What an offer does to the club's transfer budget: now, after, and whether an
 * approver has to agree (app-refresh 6). On the offer page, with "If accepted /
 * If counter lands" when there's a counter to compare, and on a new offer.
 */
export default function BudgetImpactCard({
  finance,
  side,
  feeAmount,
  counterFee = null,
  activeMode,
  weeklyWage = null,
  alreadyReserved = 0,
  addOns = 0,
  counterAddOns = addOns,
  role = null,
  theirAnswer = false,
}: {
  finance: ClubFinance | null | undefined;
  side: "buyer" | "seller";
  feeAmount: number;
  /** Optional counter amount to preview side-by-side via a segmented toggle. */
  counterFee?: number | null;
  /** When the user is actively typing a counter fee, auto-switch preview to "counter". */
  activeMode?: "accept" | "counter";
  /** Optional player weekly wage freed on seller completion. */
  weeklyWage?: number | null;
  /** What this offer already holds of the buyer's budget (`held_from_your_budget`):
   *  the free figure has it taken off, so only the difference is counted. */
  alreadyReserved?: number;
  /** Buyers: the add-ons, held with the fee because they may fall due. */
  addOns?: number;
  /** The add-ons in the counter being typed; the offer's own by default. */
  counterAddOns?: number;
  /** The viewer's role: only a manager's spending goes to an approver. */
  role?: string | null;
  /** The seller has countered, so the other club accepts, not this one. */
  theirAnswer?: boolean;
}) {
  const hasCounter = counterFee != null && counterFee > 0;
  const [mode, setMode] = useState<"accept" | "counter">(activeMode ?? "accept");

  useEffect(() => {
    if (activeMode) setMode(activeMode);
  }, [activeMode]);

  useEffect(() => {
    if (!hasCounter && mode === "counter") setMode("accept");
  }, [hasCounter, mode]);

  if (!finance) return null;

  const effectiveFee = mode === "counter" && hasCounter ? counterFee : feeAmount;
  const currentFree = Number(finance.transfer_remaining);
  const cost = effectiveFee + (mode === "counter" && hasCounter ? counterAddOns : addOns);
  const delta = side === "seller" ? effectiveFee : alreadyReserved - cost;
  const projected = currentFree + delta;
  const threshold = finance.approval_threshold != null ? Number(finance.approval_threshold) : null;
  const overBudget = side === "buyer" && projected < 0;
  // The server's rule (approvals/service.approval_required). A seller's own
  // counter spends nothing, but accepting commits the club.
  const needsApproval = role === "MANAGER" && threshold != null && cost >= threshold
    && (side === "buyer" || !(theirAnswer || (mode === "counter" && hasCounter)));

  const title = side === "buyer" ? "If you pay this"
    : theirAnswer || (mode === "counter" && hasCounter) ? "If they accept"
    : "If you accept";
  const change = side === "buyer" && delta === 0
    ? alreadyReserved > 0 ? `${formatCompactCurrency(alreadyReserved)} already held` : "Nothing held"
    : `${delta >= 0 ? "+" : "−"}${formatCompactCurrency(Math.abs(delta))}${
        side === "seller" ? " on completion"
        : delta > 0 ? " freed"
        : alreadyReserved > 0 ? ` more, with ${formatCompactCurrency(alreadyReserved)} already held` : " reserved"}`;
  const changeColour = side === "seller" ? "text-success-text" : overBudget ? "text-danger-text" : "text-text-secondary";

  const tab = (key: typeof mode, label: string) => (
    <button type="button" role="tab" aria-selected={mode === key} onClick={() => setMode(key)}
      className={`min-h-11 px-2 py-1.5 text-caption font-semibold transition-colors lg:min-h-8 ${mode === key ? SEGMENT_ON : "text-text-secondary hover:text-text"}`}>
      {label}
    </button>
  );
  const row = (label: string, value: ReactNode, sub?: ReactNode) => (
    <div className="flex items-center justify-between gap-3 border-t border-rule py-2.5 first:border-t-0">
      <dt className="shrink-0 text-body text-text">{label}</dt>
      <dd className="text-right">
        <span className="block text-section font-bold tabular-nums text-text">{value}</span>
        {sub}
      </dd>
    </div>
  );

  return (
    <section aria-labelledby="budget-impact-heading" className="bg-surface px-4 pb-1.5 pt-4 ring-1 ring-border">
      <h2 id="budget-impact-heading" className="text-section font-bold text-text">{title}</h2>
      {hasCounter && (
        <div role="tablist" aria-label="Budget scenario" className="mt-3 grid grid-cols-2 ring-1 ring-border">
          {tab("accept", `If accepted (${formatCompactCurrency(feeAmount)})`)}
          {tab("counter", "If counter lands")}
        </div>
      )}
      <dl className="mt-1">
        {row("Budget now", formatCompactCurrency(currentFree))}
        {row("Budget after",
          <span className={overBudget ? "text-danger-text" : undefined}>{formatCompactCurrency(projected)}</span>,
          <span className={`block text-small font-semibold tabular-nums ${changeColour}`}>{change}</span>)}
        {side === "seller" && weeklyWage != null && weeklyWage > 0 && row("Wage room freed", `+${formatWage(weeklyWage)}`)}
        {row("Approval needed", overBudget
          ? <span className="text-danger-text">Over budget</span>
          : needsApproval ? <span className="text-warning-text">Yes</span> : "No")}
      </dl>
    </section>
  );
}
