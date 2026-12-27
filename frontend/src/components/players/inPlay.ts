import type { BoardCard, BoardOther } from "../board/types";
import { formatCompact } from "../../lib/utils";

/** What's happening with one of our players, for My Club (app-refresh 8.3). */
export interface InPlay {
  text: string;
  link?: string;
  yourMove: boolean;
  /** How long we have, when it's our move. */
  deadline?: string | null;
  /** The deadline is the soonest of several bids'. */
  first?: boolean;
  /** Only listed: his listing, which can be withdrawn from the row. */
  listingId?: string;
  /** He can still be sold: pre-contract talks he hasn't agreed. */
  canSell?: boolean;
}

type Item = BoardCard | BoardOther;

const amountOf = (i: Item) => (i.amount == null ? null : Number(i.amount));

function bidText(o: Item): string {
  const club = o.counterparty ?? "A club";
  const amount = amountOf(o);
  if (o.is_loan) return amount ? `${club} bid ${formatCompact(amount)} to loan him` : `${club} asked to loan him`;
  return amount ? `${club} bid ${formatCompact(amount)}` : `${club} sent an offer`;
}

function dealText(d: Item): string {
  const club = d.counterparty;
  const what = d.detail.split(" · ")[0].replace(/^You: ./, (m) => m.slice(-1).toUpperCase());
  // These say why it waits, not who with.
  return !club || /^(Completes|On hold)/.test(what) ? what : `${what} with ${club}`;
}

const soonest = (items: Item[]) =>
  items.map((i) => i.deadline).filter((d): d is string => !!d).sort((a, b) => Date.parse(a) - Date.parse(b))[0] ?? null;

/** One player's state, from his card on the board's selling side. */
export function describeCard(card: BoardCard): InPlay {
  if (card.kind === "deal") {
    const yourMove = card.whose_move === "your";
    return { text: dealText(card), link: card.link, yourMove, deadline: yourMove ? card.deadline : null };
  }
  const items: Item[] = [card, ...(card.other_items ?? [])];
  const bids = items.filter((i) => i.kind === "offer");
  const toAnswer = bids.filter((i) => i.whose_move === "your");
  if (toAnswer.length > 1) {
    // A loan fee can't be ranked against a transfer fee, so then there's no best.
    const ranked = toAnswer.every((o) => !o.is_loan && amountOf(o) != null)
      ? [...toAnswer].sort((a, b) => amountOf(b)! - amountOf(a)!) : null;
    return {
      text: `${toAnswer.length} bids${ranked ? `, best ${formatCompact(amountOf(ranked[0])!)}` : ""}`,
      link: (ranked ?? toAnswer)[0].link, yourMove: true, deadline: soonest(toAnswer), first: true,
    };
  }
  if (toAnswer.length === 1) {
    return { text: bidText(toAnswer[0]), link: toAnswer[0].link, yourMove: true, deadline: toAnswer[0].deadline };
  }
  // An enquiry waiting for our reply comes before an offer waiting on them.
  const enquiries = items.filter((i) => i.kind === "enquiry");
  const asked = enquiries.filter((i) => i.whose_move === "your");
  if (asked.length > 0) {
    return {
      text: asked.length > 1 ? `${asked.length} enquiries to answer` : `${asked[0].counterparty ?? "A club"} is waiting for your reply`,
      link: asked[0].link, yourMove: true,
    };
  }
  if (bids.length > 1) return { text: `${bids.length} clubs deciding`, link: bids[0].link, yourMove: false };
  if (bids.length === 1) {
    const amount = amountOf(bids[0]);
    const club = bids[0].counterparty ?? "A club";
    return {
      text: bids[0].is_loan ? `${club} deciding on a loan` : amount ? `${club} deciding on ${formatCompact(amount)}` : `${club} deciding`,
      link: bids[0].link, yourMove: false,
    };
  }
  if (enquiries.length > 0) {
    return { text: `Waiting on ${enquiries[0].counterparty ?? "a club"}’s reply`, link: enquiries[0].link, yourMove: false };
  }
  const amount = amountOf(card);
  return { text: amount ? `Listed at ${formatCompact(amount)}` : "Listed", link: card.link, yourMove: false, listingId: card.entity_id };
}

/** Every player of ours with something going on, by player id. Completed transfers are over. */
export function inPlayFromBoard(columns: { key: string; cards: BoardCard[] }[]): Map<string, InPlay> {
  return new Map(columns.filter((c) => c.key !== "done").flatMap((c) => c.cards).map((c) => [c.player_id, describeCard(c)]));
}

/** Ours to act on first, soonest deadline first; then the rest, only-listed players last. */
export function byUrgency(a: InPlay, b: InPlay): number {
  const at = (i: InPlay) => (i.yourMove && i.deadline ? Date.parse(i.deadline) : Infinity);
  const [x, y] = [at(a), at(b)];
  return Number(b.yourMove) - Number(a.yourMove) || (x === y ? 0 : x - y) || Number(!!a.listingId) - Number(!!b.listingId);
}
