import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";

import FallbackImage from "../ui/FallbackImage";
import { buttonClasses } from "../ui/Button";
import TimeTag from "../ui/TimeTag";
import { useNow } from "../../hooks/useNow";
import { timeTone } from "../../lib/timeLeft";
import { formatCompactCurrency } from "../../lib/utils";

export interface WaitingRow {
  key: string;
  name: string;
  photoUrl?: string | null;
  position?: string | null;
  /** What there is to do. */
  reason: string;
  /** Who with: a `Direction`, or words. */
  party?: ReactNode;
  amount: number | null;
  deadline: string | null;
  /** The deadline is the first of several offers', not this amount's. */
  first?: boolean;
  /** The button's words, and where it goes. */
  action: string;
  to: string;
}

const CAP = 5;

function Row({ row, main, urgent, rule }: { row: WaitingRow; main: boolean; urgent: boolean; rule: boolean }) {
  return (
    <li className={`px-4 sm:px-5 ${urgent ? "bg-row-urgent-bg" : ""}`}>
      <div className={`flex flex-wrap items-center gap-x-3.5 gap-y-3 py-3.5 sm:flex-nowrap ${rule ? "border-t border-rule" : ""}`}>
        {/* No room for it on a phone. */}
        <span className="hidden sm:flex">
          <FallbackImage src={row.photoUrl} name={row.name} kind="player" sizeClass="h-9 w-9 text-small"
            colorClass="bg-surface-inset text-text-secondary" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="flex min-w-0 items-baseline gap-1.5">
            <span className="truncate text-section font-semibold text-text">{row.name}</span>
            {row.position && <span className="shrink-0 text-body text-text-muted">{row.position}</span>}
          </p>
          <p className="text-body text-text">{row.reason}</p>
          {row.party && <div className="mt-0.5 flex min-w-0 text-small text-text-secondary">{row.party}</div>}
        </div>
        {(row.amount != null || row.deadline) && (
          <div className="flex shrink-0 flex-col items-end gap-1">
            {row.amount != null && <span className="text-section font-bold tabular-nums text-text">{formatCompactCurrency(row.amount)}</span>}
            {row.deadline && <TimeTag at={row.deadline} first={row.first} />}
          </div>
        )}
        <Link to={row.to} aria-label={`${row.action}: ${row.name}, ${row.reason}`}
          className={`${buttonClasses(main ? "primary" : "secondary")} w-full sm:w-auto sm:min-w-[108px] sm:shrink-0`}>
          {row.action}
        </Link>
      </div>
    </li>
  );
}

/**
 * What can't move on without this person: the first card on the club's and
 * the agent's dashboards. Each row's one target is its button, and only the
 * first row's is solid (one per page). Rows come in the order given.
 */
export default function WaitingCard({ rows, emptyText = "Nothing needs you right now." }: {
  rows: WaitingRow[];
  emptyText?: ReactNode;
}) {
  const [all, setAll] = useState(false);
  const now = useNow();
  if (rows.length === 0) {
    return <p className="bg-surface px-4 py-4 text-body text-text-secondary ring-1 ring-border sm:px-5">{emptyText}</p>;
  }
  const shown = all ? rows : rows.slice(0, CAP);
  const urgent = shown.map((r) => !!r.deadline && timeTone(r.deadline, now) === "urgent");
  return (
    <section aria-labelledby="waiting-heading" className="border border-t-[3px] border-border border-t-accent bg-surface">
      <h2 id="waiting-heading" className="flex items-baseline gap-2.5 px-4 pb-3 pt-4 text-section font-bold text-text sm:px-5">
        Waiting on you <span className="text-small font-normal tabular-nums text-text-muted">{rows.length} to do</span>
      </h2>
      <ul className="pb-1">
        {shown.map((row, i) => (
          // The edge of the urgent tint is its own line.
          <Row key={row.key} row={row} main={i === 0} urgent={urgent[i]} rule={i === 0 ? !urgent[0] : urgent[i] === urgent[i - 1]} />
        ))}
      </ul>
      {rows.length > shown.length && (
        <button type="button" onClick={() => setAll(true)}
          className="min-h-11 w-full border-t border-rule px-4 text-left text-body font-semibold text-accent hover:underline sm:px-5">
          Show all {rows.length}
        </button>
      )}
    </section>
  );
}
