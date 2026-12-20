/**
 * Semantic directional pill for transfers, offers, and deals:
 * BUY (incoming cash-out), SELL (outgoing cash-in), and LOAN.
 * Uses light + dark tokens verified for 4.5:1 contrast in designSystem.test.ts.
 */
export type TransferDirection = "BUY" | "SELL" | "LOAN";

const STYLES: Record<TransferDirection, string> = {
  BUY: "bg-dir-buy-bg text-dir-buy-text ring-1 ring-dir-buy-ring",
  SELL: "bg-dir-sell-bg text-dir-sell-text ring-1 ring-dir-sell-ring",
  LOAN: "bg-dir-loan-bg text-dir-loan-text ring-1 ring-dir-loan-ring",
};

const ARROW: Record<TransferDirection, string> = {
  BUY: "←",
  SELL: "→",
  LOAN: "⇄",
};

export default function DirectionBadge({
  direction,
  counterparty,
  detail,
  className = "",
}: {
  direction: TransferDirection;
  counterparty?: string | null;
  detail?: string | null;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex max-w-full items-center gap-1 rounded-md px-2 py-0.5 text-caption font-semibold ${STYLES[direction]} ${className}`}
    >
      <span className="shrink-0">{direction}</span>
      {detail && (
        <span className="shrink-0 font-normal">· {detail}</span>
      )}
      {counterparty && (
        <span className="truncate font-medium">
          {ARROW[direction]} {counterparty}
        </span>
      )}
    </span>
  );
}
