import { useState } from "react";
import { Link } from "react-router-dom";

import FallbackImage from "../ui/FallbackImage";
import Badge from "../ui/Badge";
import { buttonClasses } from "../ui/Button";
import DirectionBadge from "../transfer/DirectionBadge";
import TransferRow from "../board/TransferRow";
import { stageLabels } from "../board/boardList";
import type { Board, BoardCard } from "../board/types";
import { positionVariant } from "../../lib/badges";
import { formatCompactCurrency } from "../../lib/utils";
import { useDeadlineCountdown } from "../../hooks/useDeadlineCountdown";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import type { DashboardItem } from "../../types/api";
import type { PlayerPosition } from "../../types/enums";
import { transfersForCard } from "./transfers";

const ACTION: Record<DashboardItem["kind"], string> = {
  approval: "Review",
  offer: "Respond",
  deal: "Open",
  enquiry: "Reply",
};

const FALLBACK_TITLE: Record<DashboardItem["kind"], string> = {
  approval: "Approval request",
  offer: "Offer",
  deal: "Deal",
  enquiry: "Enquiry",
};

const WAITING_CAP = 5;

function Deadline({ deadline }: { deadline: string | null }) {
  const result = useDeadlineCountdown(deadline);
  if (!deadline) return null;
  return (
    <span className={`text-small tabular-nums ${result.state === "danger" || result.state === "expired" ? "font-semibold text-danger-text" : "text-text-secondary"}`}>
      {result.state === "expired" ? "Expired" : result.label}
    </span>
  );
}

/** "buying from Chelsea", from the board card behind it; else the club's name. */
function partyLine(item: DashboardItem, card: BoardCard | undefined): string | null {
  if (card?.counterparty) return card.side === "BUYING" ? `buying from ${card.counterparty}` : `selling to ${card.counterparty}`;
  return item.club_name;
}

/** One thing waiting on you. Its one target is the button; the row isn't a second link. */
function WaitingRow({ item, card, stage, wide }: { item: DashboardItem; card?: BoardCard; stage: string | null; wide: boolean }) {
  const name = item.player_name ?? FALLBACK_TITLE[item.kind];
  const side = card?.side ?? item.side ?? null;
  const counterparty = card?.counterparty ?? item.club_name ?? null;
  const party = !side ? partyLine(item, card) : null;
  const amount = item.amount != null ? formatCompactCurrency(item.amount) : null;
  const verb = ACTION[item.kind];
  const button = (
    <Link to={item.link} aria-label={`${verb}: ${name}, ${item.reason}`}
      className={`${buttonClasses("primary", "sm")} ${wide ? "shrink-0" : "mt-2 w-full justify-center"}`}>
      {verb}
    </Link>
  );
  const position = card?.player_position && (
    <Badge variant={positionVariant(card.player_position as PlayerPosition)}>{card.player_position}</Badge>
  );
  const dirBadge = side && (
    <DirectionBadge direction={side === "BUYING" ? "BUY" : "SELL"} counterparty={counterparty} />
  );
  const cashHint = amount && side && !item.deadline ? (
    <span className={`block text-caption tabular-nums ${side === "SELLING" ? "font-medium text-success-text" : "text-text-muted"}`}>
      {side === "SELLING" ? `+${amount} cash in` : `−${amount} cash out`}
    </span>
  ) : null;

  if (wide) {
    return (
      <li className="flex items-center gap-3 px-3.5 py-3 hover:bg-surface-inset transition-colors">
        <FallbackImage src={item.player_photo_url} name={name} kind="player" sizeClass="h-9 w-9 text-small"
          colorClass="bg-surface-inset text-text-muted" />
        <span className="min-w-0 flex-1">
          <span className="flex min-w-0 flex-wrap items-center gap-1.5">
            <span className="truncate text-body font-semibold text-text">{name}</span>
            {position}
            {dirBadge}
          </span>
          <span className="mt-0.5 block truncate text-small">
            <span className="font-semibold text-danger-text">{item.reason}</span>
            {party && <span className="text-text-secondary"> · {party}</span>}
          </span>
        </span>
        {(amount || item.deadline) && (
          <span className="shrink-0 text-right">
            {amount && <span className="block text-body font-bold tabular-nums text-text">{amount}</span>}
            {item.deadline ? <Deadline deadline={item.deadline} /> : cashHint}
          </span>
        )}
        {button}
      </li>
    );
  }
  return (
    <li className="px-3.5 py-3 hover:bg-surface-inset transition-colors">
      <span className="flex items-start gap-3">
        <FallbackImage src={item.player_photo_url} name={name} kind="player" sizeClass="h-9 w-9 text-small"
          colorClass="bg-surface-inset text-text-muted" />
        <span className="min-w-0 flex-1">
          <span className="flex items-baseline justify-between gap-2">
            <span className="flex min-w-0 flex-wrap items-center gap-1.5">
              <span className="truncate text-body font-semibold text-text">{name}</span>
              {position}
            </span>
            {amount && <span className="shrink-0 text-body font-bold tabular-nums text-text">{amount}</span>}
          </span>
          {dirBadge && <span className="mt-1 block">{dirBadge}</span>}
          <span className="mt-0.5 block text-small font-semibold text-danger-text">{item.reason}</span>
          {(party || stage || item.deadline) && (
            <span className="flex items-baseline justify-between gap-2 text-small text-text-secondary">
              <span className="min-w-0 truncate">{[party && party[0].toUpperCase() + party.slice(1), stage].filter(Boolean).join(" · ")}</span>
              <Deadline deadline={item.deadline} />
            </span>
          )}
        </span>
      </span>
      {button}
    </li>
  );
}

/**
 * What needs you, then where your other transfers stand
 * (club-dashboard/simplified.md §4.2). "Waiting on you" is exactly the
 * server's `waiting_on_you`, the list the sidebar badge counts, in its
 * order; "In progress" is the Transfers board's open cards, each transfer
 * once: a card already waiting on you isn't repeated.
 */
export default function YourTransfersCard({ waiting, board, myPendingApprovals = 0 }: {
  waiting: DashboardItem[];
  board: Board | undefined;
  /** A member's own requests waiting on an approver: a line, never counted. */
  myPendingApprovals?: number;
}) {
  const wide = useMediaQuery("(min-width: 640px)");
  const [all, setAll] = useState(false);
  const { inProgress, cardFor } = transfersForCard(board, waiting);
  const labels = board ? stageLabels(board) : {};
  const shownWaiting = all ? waiting : waiting.slice(0, WAITING_CAP);
  const limit = wide ? 4 : 3;
  const empty = waiting.length === 0 && inProgress.length === 0;

  return (
    <section aria-labelledby="your-transfers-heading" className="overflow-hidden rounded-2xl bg-surface ring-1 ring-border">
      <div className="flex items-center gap-2 px-4 pt-4 pb-2 sm:px-5">
        <h2 id="your-transfers-heading" className="text-section font-bold text-text">Your transfers</h2>
        <Link to="/board" className="ml-auto text-small font-semibold text-accent hover:underline">All transfers →</Link>
      </div>

      {empty && (
        <p className="px-4 pb-4 text-body text-text-secondary sm:px-5">
          Nothing in progress. <Link to="/players/market" className="font-semibold text-accent hover:underline">Browse players →</Link>
        </p>
      )}

      {!empty && waiting.length === 0 && (
        <p className="px-4 pb-2 text-small text-text-muted sm:px-5">Nothing needs you right now.</p>
      )}

      {waiting.length > 0 && (
        <section aria-labelledby="waiting-heading" className="pb-2">
          <h3 id="waiting-heading" className="flex items-center gap-1.5 px-4 pb-1.5 text-caption font-bold text-text-secondary sm:px-5">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-danger" />
            Waiting on you <span className="tabular-nums">{waiting.length}</span>
          </h3>
          <ul className="mx-2.5 divide-y divide-rule-faint rounded-xl ring-1 ring-danger-ring">
            {shownWaiting.map((item) => {
              const card = cardFor(item);
              return <WaitingRow key={`${item.kind}-${item.id}`} item={item} card={card} wide={wide}
                stage={card ? labels[card.column] ?? null : null} />;
            })}
          </ul>
          {waiting.length > WAITING_CAP && !all && (
            <button type="button" onClick={() => setAll(true)}
              className="px-4 pt-2 text-small font-semibold text-accent hover:underline sm:px-5">
              Show all {waiting.length}
            </button>
          )}
        </section>
      )}

      {myPendingApprovals > 0 && (
        <Link to="/club/approvals" className="block px-4 pb-2 text-small text-text-secondary hover:text-text sm:px-5">
          {myPendingApprovals} of your request{myPendingApprovals === 1 ? " is" : "s are"} waiting for approval →
        </Link>
      )}

      {inProgress.length > 0 && (
        <section aria-labelledby="in-progress-heading" className="pt-1">
          <h3 id="in-progress-heading" className="px-4 pb-1 text-caption font-bold text-text-secondary sm:px-5">
            In progress <span className="tabular-nums">{inProgress.length}</span>
            {waiting.length === 0 && <span className="font-normal text-text-muted"> · nothing for you yet</span>}
          </h3>
          <ul className="divide-y divide-rule-faint">
            {inProgress.slice(0, limit).map((c) => (
              <li key={c.key}>
                <TransferRow card={c} side="BOTH" stageLabel={labels[c.column] ?? c.column}
                  layout={wide ? "compact" : "phone"} badges={false} />
              </li>
            ))}
          </ul>
          {inProgress.length > limit && (
            <Link to="/board" className="block border-t border-rule px-4 py-2.5 text-small font-semibold text-accent hover:underline sm:px-5">
              +{inProgress.length - limit} more on Transfers →
            </Link>
          )}
        </section>
      )}
    </section>
  );
}
