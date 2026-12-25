import type { OrderBook } from "../types/api";
import { formatCompact } from "./utils";
import { isLoan, offerHeadline } from "./offerTerms";

/** The open offers for one of your players, as his page's panel says them. */
export interface PlayerBids {
  /** One open offer per club, so also how many clubs. */
  count: number;
  /** How many wait on your club. */
  yourMove: number;
  /** The earliest deadline among those. */
  deadline: string | null;
  /** The offer to open: the highest, whose page lists the others. */
  openId: string;
  /** The highest transfer fee. Null with a loan among them, since a loan fee can't be ranked against one. */
  best: { amount: number; club: string | null } | null;
  /** Set when there is only one. `club` is null when the buyer is hidden. */
  only: { club: string | null; loan: boolean; amount: string | null; asked: string | null } | null;
}

/** Null when no offer is open. */
export function summariseBids(book: OrderBook | null | undefined): PlayerBids | null {
  const open = (book?.entries ?? []).filter((e) => e.is_active);
  if (open.length === 0) return null;

  const fees = open.filter((e) => !isLoan(e) && e.fee_amount != null);
  const top = fees.length ? fees.reduce((a, b) => (Number(b.fee_amount) > Number(a.fee_amount) ? b : a)) : null;
  // Two level top bids: the figure is still the best, but no one club made it.
  const level = !!top && fees.filter((e) => Number(e.fee_amount) === Number(top.fee_amount)).length > 1;
  const mine = open.filter((e) => e.your_move ?? !e.is_countered);
  const [one] = open;

  return {
    count: open.length,
    yourMove: mine.length,
    deadline: mine.map((e) => e.expires_at).filter((d): d is string => !!d).sort((a, b) => Date.parse(a) - Date.parse(b))[0] ?? null,
    openId: (top ?? one).id,
    best: top && fees.length === open.length ? { amount: Number(top.fee_amount), club: level ? null : top.club?.name ?? null } : null,
    only: open.length > 1 ? null : {
      club: one.club?.name ?? null,
      loan: isLoan(one),
      amount: isLoan(one) || one.fee_amount != null ? offerHeadline(one, formatCompact) : null,
      asked: one.asked_amount != null ? formatCompact(Number(one.asked_amount)) : null,
    },
  };
}
