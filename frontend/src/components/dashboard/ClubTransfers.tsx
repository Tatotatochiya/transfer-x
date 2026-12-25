import { Link } from "react-router-dom";

import type { Board, BoardCard } from "../board/types";
import Direction, { directionText } from "../transfer/Direction";
import TimeTag from "../ui/TimeTag";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import { useNow } from "../../hooks/useNow";
import { timeLabel } from "../../lib/timeLeft";
import { formatCompactCurrency } from "../../lib/utils";
import type { DashboardItem } from "../../types/api";
import WaitingCard, { type WaitingRow } from "./WaitingCard";
import { groupWaiting, progressStatus, transfersForCard, type WaitingGroup } from "./transfers";

const ACTION: Record<DashboardItem["kind"], string> = {
  approval: "Review", offer: "Respond", deal: "Open", enquiry: "Reply",
};
const UNNAMED: Record<DashboardItem["kind"], string> = {
  approval: "Approval request", offer: "Offer", deal: "Deal", enquiry: "Enquiry",
};

function toRow(item: WaitingGroup, position: string | null): WaitingRow {
  const several = item.offers > 1;
  return {
    key: `${item.kind}-${item.id}`,
    name: item.player_name ?? UNNAMED[item.kind],
    photoUrl: item.player_photo_url,
    position,
    reason: item.reason,
    party: item.side ? <Direction side={item.side} club={item.club_name} loan={item.is_loan} /> : item.club_name,
    amount: item.amount != null ? Number(item.amount) : null,
    deadline: item.deadline,
    first: several,
    action: several ? "Compare" : ACTION[item.kind],
    to: item.link,
  };
}

/** A transfer that's someone else's move: quieter than the rows above it, and the row is the link. */
function ProgressRow({ card }: { card: BoardCard }) {
  const now = useNow();
  const direction = { side: card.side, club: card.counterparty };
  const status = progressStatus(card);
  const fee = card.amount != null ? formatCompactCurrency(Number(card.amount)) : null;
  const label = [card.player_name, directionText(direction), status, fee, card.deadline && timeLabel(card.deadline, { now })]
    .filter(Boolean).join(", ");
  return (
    <li className="border-t border-border">
      <Link to={card.link} aria-label={label}
        className="flex min-h-11 items-center gap-3 px-1 py-2.5 text-text-secondary no-underline hover:bg-surface-inset sm:px-5">
        <span className="min-w-0 flex-1">
          <span className="flex min-w-0 items-baseline gap-1.5">
            <span className="truncate text-body font-semibold">{card.player_name}</span>
            {card.player_position && <span className="shrink-0 text-small text-text-muted">{card.player_position}</span>}
          </span>
          <Direction {...direction} />
          <span className="block text-small sm:hidden">{status}</span>
        </span>
        <span className="hidden w-[210px] shrink-0 text-small sm:block">{status}</span>
        <span className="w-[84px] shrink-0 text-right">
          {fee && <span className="block text-body font-semibold tabular-nums">{fee}</span>}
          {card.deadline && <TimeTag at={card.deadline} yours={false} />}
        </span>
      </Link>
    </li>
  );
}

/**
 * The club Dashboard's transfers (app-refresh section 5): what's waiting on
 * you in its own card, then what's moving without you, with no card.
 */
export default function ClubTransfers({ waiting, board, myPendingApprovals = 0 }: {
  /** The server's list; undefined while it loads. */
  waiting: DashboardItem[] | undefined;
  board: Board | undefined;
  /** A member's own requests waiting on an approver: a line, never counted. */
  myPendingApprovals?: number;
}) {
  const limit = useMediaQuery("(min-width: 640px)") ? 4 : 3;
  const { inProgress, positionOf } = transfersForCard(board, waiting ?? []);
  const more = inProgress.length - limit;

  return (
    <div className="min-w-0 space-y-5">
      {waiting && <WaitingCard rows={groupWaiting(waiting).map((item) => toRow(item, positionOf(item)))} />}

      {myPendingApprovals > 0 && (
        <Link to="/club/approvals" className="block px-1 text-small text-text-secondary hover:text-text sm:px-5">
          {myPendingApprovals} of your request{myPendingApprovals === 1 ? " is" : "s are"} waiting for approval
        </Link>
      )}

      {waiting && board && (
        <section aria-labelledby="in-progress-heading">
          <h2 id="in-progress-heading" className="flex flex-wrap items-baseline gap-x-2.5 px-1 pb-2.5 text-section font-bold text-text sm:px-5">
            In progress{" "}
            <span className="text-small font-normal text-text-muted">{inProgress.length ? "nothing for you to do" : "nothing yet"}</span>
          </h2>
          {inProgress.length > 0 && (
            <ul>{inProgress.slice(0, limit).map((c) => <ProgressRow key={c.key} card={c} />)}</ul>
          )}
          <p className="border-t border-border px-1 pt-3 text-body sm:px-5">
            {inProgress.length > 0 || waiting.length > 0 ? (
              <Link to="/board" className="font-semibold text-accent hover:underline">
                All transfers{more > 0 ? ` (${more} more in progress)` : ""}
              </Link>
            ) : (
              <Link to="/players/market" className="font-semibold text-accent hover:underline">Browse players</Link>
            )}
          </p>
        </section>
      )}
    </div>
  );
}
