import type { Club } from "../../types/api";
import { formatCompact } from "../../lib/utils";

const count = (total: number) => `${total.toLocaleString("en-GB")} player${total === 1 ? "" : "s"}`;

/**
 * The page's title row (browse-players-focus §5.10): "Browse players" with a
 * club's own budget on the right, from /clubs/me. On a phone the count and
 * the wage room move to `MarketCountLine`, so title and budget fit one line.
 */
export default function MarketHeader({ total, club, compact = false }: {
  total?: number;
  /** A club's own finance; absent for anyone else. */
  club?: Club | null;
  /** Below 640px. */
  compact?: boolean;
}) {
  const f = club?.finance;
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <div className="flex min-w-0 items-baseline gap-3">
        <h1 className="text-title-sm sm:text-title font-bold tracking-[-0.01em] text-text lg:text-title">Browse players</h1>
        {!compact && total != null && <span className="shrink-0 text-small text-text-muted" aria-live="polite">{count(total)}</span>}
      </div>
      {f && (
        <p className="text-small text-text-secondary sm:text-body">
          <span className="font-semibold text-text">{formatCompact(Number(f.transfer_remaining))}</span> to spend
          {!compact && <> · <span className="font-semibold text-text">{formatCompact(Number(f.wage_remaining_weekly))}</span> a week in wages</>}
        </p>
      )}
    </div>
  );
}

/** Phones: "673 players · £187.8M a week in wages", above the list. */
export function MarketCountLine({ total, club }: { total?: number; club?: Club | null }) {
  const f = club?.finance;
  return (
    <p className="text-small text-text-muted">
      {total != null && <span aria-live="polite">{count(total)}</span>}
      {total != null && f && " · "}
      {f && <>{formatCompact(Number(f.wage_remaining_weekly))} a week in wages</>}
    </p>
  );
}
