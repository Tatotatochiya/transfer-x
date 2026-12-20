import type { ClubFinance } from "../../types/api";
import { formatCompactCurrency } from "../../lib/utils";

/**
 * Reusable live "What this does to your money" card for the full-app
 * OfferDetailPage and CreateOfferPage (ported from Lite mode P2-B).
 * Shows current free transfer budget -> projected after deal with signed delta,
 * plus approval threshold status. Never skips full-app confirmation dialogs.
 */
export default function BudgetImpactCard({
  finance,
  side,
  feeAmount,
  alreadyReserved = 0,
  className = "",
}: {
  finance: ClubFinance | null | undefined;
  side: "buyer" | "seller";
  feeAmount: number;
  /** Any amount this offer already reserves from the buyer's budget (so we show the incremental delta). */
  alreadyReserved?: number;
  className?: string;
}) {
  if (!finance) return null;

  const currentFree = Number(finance.transfer_remaining);
  const delta = side === "seller" ? feeAmount : -(feeAmount - alreadyReserved);
  const projected = currentFree + delta;
  const threshold = finance.approval_threshold != null ? Number(finance.approval_threshold) : null;
  const overBudget = side === "buyer" && projected < 0;
  const needsApproval = side === "buyer" && (overBudget || (threshold != null && feeAmount >= threshold));

  const toneCls =
    side === "seller"
      ? "bg-success-bg ring-success-ring"
      : overBudget
      ? "bg-danger-bg ring-danger-ring"
      : "bg-surface-inset ring-border";

  const projectedCls =
    side === "seller"
      ? "text-success-text"
      : overBudget
      ? "text-danger-text"
      : "text-text";

  return (
    <section
      aria-label="Budget impact"
      className={`rounded-xl bg-surface p-4 ring-1 ring-border ${className}`}
    >
      <p className="text-caption font-semibold text-text-secondary">
        What this does to your money
      </p>

      <div className={`mt-2.5 rounded-lg p-3 ring-1 ${toneCls}`}>
        <p className="text-caption text-text-muted">Transfer budget free</p>
        <div className="mt-0.5 flex flex-wrap items-baseline gap-2 tabular-nums">
          <span className="text-small text-text-muted line-through">
            {formatCompactCurrency(currentFree)}
          </span>
          <span aria-hidden className="text-text-muted">→</span>
          <span className={`text-headline font-bold ${projectedCls}`}>
            {formatCompactCurrency(projected)}
          </span>
        </div>
        <p className={`mt-1 text-caption font-semibold tabular-nums ${side === "seller" ? "text-success-text" : overBudget ? "text-danger-text" : "text-text-secondary"}`}>
          {delta >= 0 ? "+" : "−"}{formatCompactCurrency(Math.abs(delta))}
          {side === "seller" ? " on completion" : alreadyReserved > 0 ? " additional reserve" : " reserved"}
        </p>
      </div>

      <div className="mt-2.5 flex items-center justify-between text-caption">
        <span className="text-text-muted">Approval</span>
        <span className={`font-semibold ${needsApproval ? "text-warning-text" : "text-success-text"}`}>
          {side === "seller"
            ? "Within authority"
            : overBudget
            ? "Over budget · approval required"
            : needsApproval
            ? "Will go to approval"
            : "Within authority"}
        </span>
      </div>
    </section>
  );
}
