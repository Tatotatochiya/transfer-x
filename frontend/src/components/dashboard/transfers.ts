import { boardRows, stageStep } from "../board/boardList";
import type { Board, BoardCard } from "../board/types";
import type { DashboardItem } from "../../types/api";

/** A link without its query string, hash or trailing slash, for matching. */
export function normaliseLink(link: string): string {
  const path = link.split(/[?#]/)[0];
  return path.length > 1 ? path.replace(/\/+$/, "") : path;
}

const time = (iso: string | null) => (iso ? new Date(iso).getTime() : 0);

/** One row under Waiting on you: an item, or several offers for one player. */
export interface WaitingGroup extends DashboardItem {
  /** How many offers it stands for; 1 for a single item. */
  offers: number;
}

const byDeadline = (a: DashboardItem, b: DashboardItem) =>
  (a.deadline ? time(a.deadline) : Infinity) - (b.deadline ? time(b.deadline) : Infinity) || 0;

/** Several offers for one of our players, as one decision (app-refresh 5.1). */
function groupOffers(offers: DashboardItem[]): WaitingGroup {
  const soonest = [...offers].sort(byDeadline)[0];
  // A loan fee can't be ranked against a transfer fee, so then there's no best.
  const ranked = offers.every((o) => !o.is_loan && o.amount != null)
    ? [...offers].sort((a, b) => Number(b.amount) - Number(a.amount)) : null;
  const best = ranked?.[0];
  const tied = ranked != null && Number(ranked[0].amount) === Number(ranked[1].amount);
  const named = best?.club_name && !best.club_hidden && !tied;
  return {
    ...(best ?? soonest),
    reason: `${offers.length} offers to compare${named ? `, best from ${best.club_name}` : ""}`,
    club_name: `${offers.length} clubs`,
    amount: best?.amount ?? null,
    deadline: soonest.deadline,
    is_loan: offers.every((o) => o.is_loan),
    offers: offers.length,
  };
}

/**
 * The rows under Waiting on you: offers for one of our own players become one
 * row, everything else keeps its own. Earliest deadline first, then the rest
 * in the server's order. The server counts the same way (`rows_waiting`).
 */
export function groupWaiting(items: DashboardItem[]): WaitingGroup[] {
  const groups = new Map<string, DashboardItem[]>();
  for (const item of items) {
    const key = item.kind === "offer" && item.side === "SELLING" && item.player_id
      ? `offers:${item.player_id}` : `${item.kind}:${item.id}`;
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return [...groups.values()]
    .map((g) => (g.length > 1 ? groupOffers(g) : { ...g[0], offers: 1 }))
    .sort(byDeadline);
}

/** What a transfer nobody here has to act on is waiting for: "Waiting on Leeds", "Personal terms". */
export function progressStatus(card: BoardCard): string {
  const on = card.kind === "offer" && card.detail.match(/waiting on (.+)$/i);
  return on ? `Waiting on ${on[1]}` : card.detail.replace(/\s*·\s*/g, ", ");
}

/**
 * The Dashboard's transfers: `inProgress` is every open board card that isn't
 * already under Waiting on you (matched by link), furthest stage first, then
 * most recently updated. `positionOf` finds a waiting item's position on the
 * board, by its link or its player.
 */
export function transfersForCard(board: Board | undefined, waiting: DashboardItem[]): {
  inProgress: BoardCard[];
  positionOf: (item: DashboardItem) => string | null;
} {
  const rows = board ? boardRows(board).filter((c) => c.column !== "done") : [];
  const byLink = new Map(rows.map((c) => [normaliseLink(c.link), c]));
  const byPlayer = new Map(rows.map((c) => [c.player_id, c]));
  const waitingLinks = new Set(waiting.map((w) => normaliseLink(w.link)));
  const inProgress = rows
    .filter((c) => !waitingLinks.has(normaliseLink(c.link)))
    .sort((a, b) => stageStep(b.column) - stageStep(a.column) || time(b.updated_at) - time(a.updated_at));
  const positionOf = (item: DashboardItem) =>
    (byLink.get(normaliseLink(item.link)) ?? (item.player_id ? byPlayer.get(item.player_id) : undefined))?.player_position ?? null;
  return { inProgress, positionOf };
}
