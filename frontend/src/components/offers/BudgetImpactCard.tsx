import { useEffect, useState } from "react";
import type { ClubFinance } from "../../types/api";
import { formatCompactCurrency, formatWage } from "../../lib/utils";

/**
 * Reusable live "What this does to your money" card for OfferDetailPage and
 * CreateOfferPage. Shows transfer budget free before -> after with signed
 * delta, optional "If you accept / If counter lands" mode toggle, weekly wage
 * room freed (sellers), and live approval status.
 */
export default function BudgetImpactCard({
  finance,
  side,
  feeAmount,
  counterFee = null,
  activeMode,
  weeklyWage = null,
  clubName = null,
  alreadyReserved = 0,
  addOns = 0,
  counterAddOns = addOns,
  role = null,
  className = "",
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
  /** Club name for the ledger attribution footer. */
  clubName?: string | null;
  /** What this offer already holds of the buyer's budget (`held_from_your_budget`):
   *  the free figure has it taken off, so only the difference is counted. */
  alreadyReserved?: number;
  /** Buyers: the add-ons, held with the fee because they may fall due. */
  addOns?: number;
  /** The add-ons in the counter being typed; the offer's own by default. */
  counterAddOns?: number;
  /** The viewer's role: only a manager's spending goes to an approver. */
  role?: string | null;
  className?: string;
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
    && (side === "buyer" || !(mode === "counter" && hasCounter));

  const toneCls =
    side === "seller"
      ? "bg-success-bg ring-success-ring"
      : overBudget
      ? "bg-danger-bg ring-danger-ring"
      : "bg-accent-bg ring-accent-ring";

  const projectedCls =
    side === "seller"
      ? "text-success-text"
      : overBudget
      ? "text-danger-text"
      : "text-text";

  return (
    <section
      aria-label="Budget impact"
      className={`rounded-xl bg-surface p-4 ring-1 ring-border shadow-[0_1px_2px_rgba(16,24,40,0.05)] ${className}`}
    >
      <p className="text-small font-bold text-text">
        What this does to your money
      </p>

      {hasCounter && (
        <div role="tablist" aria-label="Budget scenario" className="mt-3 grid grid-cols-2 gap-1 rounded-lg bg-surface-inset p-1 ring-1 ring-border">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "accept"}
            onClick={() => setMode("accept")}
            className={`rounded-md px-2 py-1 text-caption font-semibold transition-colors ${
              mode === "accept"
                ? "bg-surface text-text ring-1 ring-border shadow-xs"
                : "text-text-muted hover:text-text"
            }`}
          >
            If accepted ({formatCompactCurrency(feeAmount)})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "counter"}
            onClick={() => setMode("counter")}
            className={`rounded-md px-2 py-1 text-caption font-semibold transition-colors ${
              mode === "counter"
                ? "bg-surface text-text ring-1 ring-border shadow-xs"
                : "text-text-muted hover:text-text"
            }`}
          >
            If counter lands
          </button>
        </div>
      )}

      <div className={`mt-3 rounded-xl p-3.5 ring-1 ${toneCls}`}>
        <p className="text-caption font-medium text-text-secondary">Transfer budget free</p>
        <div className="mt-1 flex flex-wrap items-baseline gap-2 tabular-nums">
          {delta !== 0 && (
            <>
              <span className="text-small text-text-muted line-through">
                {formatCompactCurrency(currentFree)}
              </span>
              <span aria-hidden className="text-text-muted">→</span>
            </>
          )}
          <span className={`text-title font-bold ${projectedCls}`}>
            {formatCompactCurrency(projected)}
          </span>
        </div>
        <p
          className={`mt-1 text-caption font-semibold tabular-nums ${
            side === "seller" ? "text-success-text" : overBudget ? "text-danger-text" : "text-text-secondary"
          }`}
        >
          {side === "buyer" && delta === 0
            ? alreadyReserved > 0 ? `${formatCompactCurrency(alreadyReserved)} already held for this offer` : "Nothing held"
            : <>
                {delta >= 0 ? "+" : "−"}
                {formatCompactCurrency(Math.abs(delta))}
                {side === "seller" ? " on completion"
                  : delta > 0 ? " freed"
                  : alreadyReserved > 0 ? ` more, with ${formatCompactCurrency(alreadyReserved)} already held` : " reserved"}
              </>}
        </p>
      </div>

      <div className="mt-2.5 space-y-2">
        {side === "seller" && weeklyWage != null && weeklyWage > 0 && (
          <div className="flex items-center justify-between rounded-lg bg-surface-inset px-3 py-2 text-caption ring-1 ring-border">
            <span className="text-text-muted">Wage room freed</span>
            <span className="font-bold text-text tabular-nums">+{formatWage(weeklyWage)}</span>
          </div>
        )}
        <div className="flex items-center justify-between rounded-lg bg-surface-inset px-3 py-2 text-caption ring-1 ring-border">
          <span className="text-text-muted">Approval required?</span>
          <span className={`font-semibold ${overBudget ? "text-danger-text" : needsApproval ? "text-warning-text" : "text-success-text"}`}>
            {overBudget
              ? "Over budget"
              : needsApproval
              ? "Yes (approval)"
              : "No (within authority)"}
          </span>
        </div>
      </div>

      <p className="mt-2.5 text-caption text-text-muted">
        Calculated live from {clubName ? `${clubName}'s` : "your"} finance ledger.
      </p>
    </section>
  );
}
