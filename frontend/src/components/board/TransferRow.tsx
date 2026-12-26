import { Link } from "react-router-dom";

import { formatCompactCurrency } from "../../lib/utils";
import { timeLabel } from "../../lib/timeLeft";
import { useNow } from "../../hooks/useNow";
import { Estimate } from "../ui/Money";
import FallbackImage from "../ui/FallbackImage";
import TimeTag from "../ui/TimeTag";
import Direction, { directionText, type DirectionProps } from "../transfer/Direction";
import { ChasedBadge, StalledBadge, stalledDays } from "../transfer/ReminderBadges";
import { cardDeadline, detailAfterStage, stageStep } from "./boardList";
import StageSteps from "./StageSteps";
import type { BoardCard, Side } from "./types";

/** The words beside the player: "Buying from Liverpool", or "from Liverpool"
 *  with one side picked. */
function partyText(card: BoardCard, side: Side): string {
  if (side === "BOTH") return directionText(directionOf(card));
  if (card.counterparty) return card.side === "BUYING" ? `from ${card.counterparty}` : `to ${card.counterparty}`;
  return card.kind === "listing" ? "Listed" : "";
}

function directionOf(card: BoardCard): DirectionProps {
  return { side: card.side, club: card.counterparty, detail: !card.counterparty && card.kind === "listing" ? "listed" : null };
}

function Badges({ card }: { card: BoardCard }) {
  const yours = card.whose_move === "your";
  const chased = yours && card.chased;
  const stalled = card.whose_move === "their" && stalledDays(card.updated_at) != null;
  if (!chased && !stalled && (card.others === 0 || !!card.other_items?.length)) return null;
  return (
    <span className="mt-1.5 flex flex-wrap items-center gap-2">
      {chased ? <ChasedBadge escalated={card.chased === "ESCALATED"} /> : stalled ? <StalledBadge since={card.updated_at} /> : null}
      {card.others > 0 && !card.other_items?.length && <span className="text-small text-text-muted">+{card.others} more</span>}
    </span>
  );
}

/**
 * One transfer below 1280px (transfers-board-mobile §4.4): a link to its
 * page. The player's name is plain text so links don't nest. `layout`
 * "phone" stacks it; "tablet" lays it in the list's columns.
 */
export default function TransferRow({ card, side, stageLabel, layout }: {
  card: BoardCard;
  side: Side;
  /** The column's label from the API. */
  stageLabel: string;
  layout: "phone" | "tablet";
}) {
  const now = useNow();
  const yours = card.whose_move === "your";
  const done = stageStep(card.column) === 6;
  const stage = done ? "Completed" : stageLabel;
  const detail = detailAfterStage(card, stageLabel);
  const time = cardDeadline(card);
  const left = time.at ? timeLabel(time.at, { now, first: time.first }) : null;
  const party = partyText(card, side);
  const direction = side === "BOTH" ? <Direction {...directionOf(card)} /> : null;
  const fee = card.amount != null ? formatCompactCurrency(Number(card.amount)) : null;
  const label = [card.player_name, party, fee, stage, detail, left].filter(Boolean).join(", ");
  // Coloured only when it's waiting on this viewer.
  const due = time.at && <TimeTag at={time.at} yours={time.yours} first={time.first} />;
  const photo = (
    <FallbackImage src={card.player_photo_url} name={card.player_name} kind="player" sizeClass="h-10 w-10 text-small"
      colorClass="bg-surface-inset text-text-muted" />
  );
  const stageLine = (
    <span className={`flex min-w-0 gap-2 text-caption ${layout === "phone" ? "items-baseline" : "items-center"}`}>
      <StageSteps column={card.column} label={stageLabel} yourMove={yours} />
      <span className="min-w-0">
        <span className={`font-semibold ${done ? "text-success-text" : "text-text"}`}>{stage}</span>
        {detail && layout === "phone" && (
          <span className={yours ? "font-semibold text-accent" : "text-text-secondary"}> · {detail}</span>
        )}
      </span>
    </span>
  );
  const shownBadges = <Badges card={card} />;
  const LINK = "block px-4 py-3 text-left no-underline hover:bg-surface-inset focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent";

  if (layout === "tablet") {
    return (
      <Link to={card.link} aria-label={label}
        className={`${LINK} grid min-h-[64px] grid-cols-[40px_minmax(0,1fr)_184px_72px_156px_16px] min-[860px]:grid-cols-[40px_minmax(0,1fr)_220px_72px_156px_16px] items-center gap-x-3`}>
        {photo}
        <span className="min-w-0">
          <span className="flex min-w-0 items-baseline gap-1.5">
            <span className="truncate text-body font-semibold text-text">{card.player_name}</span>
            {card.player_position && <span className="shrink-0 text-small text-text-muted">{card.player_position}</span>}
          </span>
          {direction ? <span className="mt-0.5 block">{direction}</span> : party && <span className="block truncate text-small text-text-secondary">{party}</span>}
          {shownBadges}
        </span>
        <span className="min-w-0">
          {stageLine}
          {detail && (
            <span className={`mt-0.5 block text-caption ${yours ? "font-semibold text-accent" : "text-text-secondary"}`}>{detail}</span>
          )}
        </span>
        <span className="text-right text-body font-bold tabular-nums text-text">
          {fee}{fee && <Estimate value={card.amount} />}
        </span>
        <span className="text-right">{due}</span>
        <span aria-hidden className="text-text-muted">›</span>
      </Link>
    );
  }

  return (
    <Link to={card.link} aria-label={label} className={`${LINK} flex min-h-[64px] items-start gap-3`}>
      {photo}
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline justify-between gap-2">
          <span className="flex min-w-0 items-baseline gap-1.5">
            <span className="truncate text-body font-semibold text-text">{card.player_name}</span>
            {card.player_position && <span className="shrink-0 text-small text-text-muted">{card.player_position}</span>}
          </span>
          {fee && (
            <span className="shrink-0 text-body font-bold tabular-nums text-text">{fee}<Estimate value={card.amount} /></span>
          )}
        </span>
        {(direction || party || due) && (
          <span className="mt-1 flex flex-wrap items-center justify-between gap-2">
            <span className="min-w-0 truncate text-small text-text-secondary">{direction ?? party}</span>
            {due && <span className="shrink-0">{due}</span>}
          </span>
        )}
        <span className="mt-1.5 block">{stageLine}</span>
        {shownBadges}
      </span>
      <span aria-hidden className="self-center text-text-muted">›</span>
    </Link>
  );
}
