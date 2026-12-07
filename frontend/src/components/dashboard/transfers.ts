import { boardRows, stageStep } from "../board/boardList";
import type { Board, BoardCard } from "../board/types";
import type { DashboardItem } from "../../types/api";

/** A link without its query string, hash or trailing slash, for matching. */
export function normaliseLink(link: string): string {
  const path = link.split(/[?#]/)[0];
  return path.length > 1 ? path.replace(/\/+$/, "") : path;
}

const time = (iso: string | null) => (iso ? new Date(iso).getTime() : 0);

/**
 * The Dashboard's Your transfers card (club-dashboard/simplified.md §4.2):
 * `inProgress` is every open board card that isn't already under Waiting on
 * you (matched by link), furthest stage first, then most recently updated.
 * `cardFor` finds the board card behind a waiting item, for its position,
 * side and stage.
 */
export function transfersForCard(board: Board | undefined, waiting: DashboardItem[]): {
  inProgress: BoardCard[];
  cardFor: (item: DashboardItem) => BoardCard | undefined;
} {
  const rows = board ? boardRows(board).filter((c) => c.column !== "done") : [];
  const byLink = new Map(rows.map((c) => [normaliseLink(c.link), c]));
  const waitingLinks = new Set(waiting.map((w) => normaliseLink(w.link)));
  const inProgress = rows
    .filter((c) => !waitingLinks.has(normaliseLink(c.link)))
    .sort((a, b) => stageStep(b.column) - stageStep(a.column) || time(b.updated_at) - time(a.updated_at));
  return { inProgress, cardFor: (item) => byLink.get(normaliseLink(item.link)) };
}
