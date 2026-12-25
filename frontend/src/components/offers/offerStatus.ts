import type { Offer, OfferEvent, OrderBook } from "../../types/api";
import type { LiteOfferCard } from "../../hooks/useLite";
import { buyerLabel } from "../../lib/buyerIdentity";
import { offerStatusLabel } from "../../lib/badges";
import { lastChange, standingMoves, type TermChange } from "../../lib/offerChanges";
import { isLoan, loanPeriod, offerHeadline } from "../../lib/offerTerms";
import { formatCompact, formatCurrency, formatDate } from "../../lib/utils";

/**
 * What the offer page's status card says, for every state and viewer
 * (offer-room-focus §5.4). Pure: the page passes in who is looking and
 * whether they can act, computed exactly as before, and the Lite card when
 * it has loaded. The first matching row of the spec's table wins.
 */

export type OfferTone = "you" | "wait" | "hold" | "info" | "done" | "closed";

export type OfferAction =
  | { kind: "accept"; label: string; highlight?: boolean }
  | { kind: "counter"; label: "Counter" }
  | { kind: "reject"; label: "Reject this offer" }
  | { kind: "raise"; label: "Raise your offer" }
  | { kind: "open-messages"; label: string }
  | { kind: "view-deal"; label: "View the deal" }
  | { kind: "view-approvals"; label: "Open approvals" };

export interface OfferStatusView {
  tone: OfferTone;
  overline: string;
  meta?: string;
  headline: string;
  body?: string;
  changes: TermChange[];
  primary?: OfferAction;
  secondary?: OfferAction;
  /** Reject, rendered as a danger text button. */
  tertiary?: OfferAction;
}

export interface OfferViewer {
  side: "buyer" | "seller" | null;
  isMyTurn: boolean;
  canWrite: boolean;
  card?: LiteOfferCard;
  pushAction: string | null;
  myClubId?: string;
  now?: Date;
  /** The buyer's place among the open offers, from the order book once loaded. */
  ranking?: BuyerRanking | null;
  /** The seller's: where this offer stands among the open ones (sellerRanking). */
  standing?: SellerStanding | null;
}

const DAY = 86_400_000;

export interface BuyerRanking {
  /** The heading's suffix: "Leading", "2nd of 4". */
  short: string;
  /** For the waiting status card. */
  sentence: string;
}

const ordinal = (n: number) => {
  const tens = n % 100;
  const suffix = tens >= 11 && tens <= 13 ? "th" : (["th", "st", "nd", "rd"][n % 10] ?? "th");
  return `${n}${suffix}`;
};

/**
 * Where the buyer's offer stands among the open offers, so the tab and the
 * status card can say it without a click. The order book ranks by fee and
 * sends a rank only when the seller shares it and another offer competes, so a
 * lone bidder is never told it's alone (review R-05).
 */
export function buyerRanking(book: OrderBook | null | undefined): BuyerRanking | null {
  if (!book || book.role !== "buyer") return null;
  const n = book.active_count ?? 0;
  if (book.your_rank == null || n <= 1) {
    return book.other_interest ? { short: "Other interest", sentence: "There's other interest in this player." } : null;
  }
  if (book.is_leading) return { short: "Leading", sentence: `Yours is the leading offer of ${n}.` };
  return { short: `${ordinal(book.your_rank)} of ${n}`, sentence: `You're ${ordinal(book.your_rank)} of ${n} offers.` };
}

export interface SellerStanding {
  /** For the status card. */
  sentence: string;
  /** Another club has an open, higher bid: Counter comes before Accept. */
  outbid: boolean;
}

/**
 * Where this offer stands among the open offers for the seller's player, so
 * the status card can say it. The seller already sees every offer in its order
 * book. Transfer fees only: a loan has no standing, and none counts as a rival.
 */
export function sellerRanking(book: OrderBook | null | undefined, offerId: string): SellerStanding | null {
  if (!book || book.role !== "seller") return null;
  const open = book.entries.filter((e) => e.is_active);
  const bids = open.filter((e) => !isLoan(e) && e.fee_amount != null);
  const mine = bids.find((e) => e.id === offerId);
  if (!mine) return null;
  const fee = Number(mine.fee_amount);
  const n = bids.length;
  if (n === 1) {
    return { sentence: open.length === 1 ? "It's the only offer for him." : "It's the only transfer fee offered for him.", outbid: false };
  }
  const best = bids.reduce((a, b) => (Number(b.fee_amount) > Number(a.fee_amount) ? b : a));
  const top = Number(best.fee_amount);
  if (top > fee) {
    return {
      sentence: `${best.club?.name ?? "Another club"} ${best.club ? "have" : "has"} offered ${formatCompact(top - fee)} more (${formatCompact(top)}).`,
      outbid: true,
    };
  }
  const level = bids.some((e) => e.id !== offerId && Number(e.fee_amount) === fee);
  return { sentence: `It's the ${level ? "joint best" : "best"} of ${n} offers.`, outbid: false };
}

/** The first letter upper-cased: a masked buyer ("an undisclosed club") can open a sentence. */
export function cap(s: string): string {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

const time = (d: Date) => d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });

/** "18:00 today", "18:00 tomorrow", "Fri 13 Nov, 18:00", or a date and time
 *  (§5.4; the exact time always shows, ADR 0014). Null without a deadline. */
export function deadlineText(expiresAt: string | null | undefined, now: Date): { text: string; urgent: boolean } | null {
  if (!expiresAt) return null;
  const at = new Date(expiresAt);
  const ms = at.getTime() - now.getTime();
  if (ms <= 0) return { text: "deadline passed", urgent: true };
  const startOf = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((startOf(at) - startOf(now)) / DAY);
  const text = days === 0 ? `${time(at)} today`
    : days === 1 ? `${time(at)} tomorrow`
    : days <= 6 ? `${at.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })}, ${time(at)}`
    : `${formatDate(expiresAt)}, ${time(at)}`;
  return { text, urgent: ms < DAY };
}

/** What the accept confirmation says is being agreed. For a loan with an
 *  obligation that includes a sale, which "Accept this offer?" never said. */
export function acceptMessage(offer: Offer): string {
  if (!isLoan(offer)) return "This agrees the terms and opens the deal, where the transfer is completed.";
  const buyer = buyerLabel(offer, "the borrowing club");
  const lines = [`Loan ${offer.player?.name ?? "the player"} to ${buyer}, ${loanPeriod(offer)}.`];
  const purchase = loanPurchaseSentence(offer, buyer);
  if (purchase) lines.push(purchase);
  return lines.join(" ");
}

/** Full figures in the accept confirmation; compact on the status card. */
function loanPurchaseSentence(offer: Offer, buyer: string, format: (v: number) => string = formatCurrency): string | null {
  if (offer.obligation_to_buy && offer.option_to_buy != null) {
    return `This includes an obligation: he transfers permanently for ${format(Number(offer.option_to_buy))} when the loan ends` +
      (offer.obligation_conditions ? `, conditional on: ${offer.obligation_conditions}.` : ".");
  }
  if (offer.option_to_buy != null) {
    return `${cap(buyer)} may buy him for ${format(Number(offer.option_to_buy))} during the loan.`;
  }
  return null;
}

/** The other club as this viewer may name it; a masked buyer stays masked. */
export function otherName(offer: Offer, side: "buyer" | "seller" | null, card?: LiteOfferCard): string {
  if (side === "buyer") return offer.to_club?.name ?? "the selling club";
  return card?.other_club ?? buyerLabel(offer, "the buying club");
}

function lastMove(offer: Offer, actor: (e: OfferEvent) => boolean): OfferEvent | undefined {
  const moves = standingMoves(offer.events).filter(actor);
  return moves[moves.length - 1];
}

export function getOfferStatus(offer: Offer, viewer: OfferViewer): OfferStatusView {
  const now = viewer.now ?? new Date();
  const { side, card, myClubId } = viewer;
  const P = offer.player?.name ?? "the player";
  const other = otherName(offer, side, card);
  const Other = cap(other);
  const amount = offerHeadline(offer, formatCompact);
  const loan = isLoan(offer);
  const closedBody = "The terms and conversation stay here as the record.";
  const base = { changes: [] as TermChange[] };

  // 1–4: closed.
  if (offer.status === "ACCEPTED") {
    return {
      ...base, tone: "done", overline: "Accepted", meta: formatDate(offer.last_action_at),
      headline: "This offer became a deal",
      secondary: offer.deal ? { kind: "view-deal", label: "View the deal" } : undefined,
    };
  }
  if (offer.status === "REJECTED") {
    // Who rejected is on the rejection event. Rejecting isn't a move, so
    // last_actor_club_id still names whoever made the last offer or counter:
    // the other side. An event with no actor is either an anonymous buyer
    // (masked for the seller) or a rival's offer turned down when the player
    // signed elsewhere, which was the seller's doing.
    const rejected = [...(offer.events ?? [])].reverse().find((e) => e.event_type === "REJECTED");
    const rejecter = !rejected
      ? (offer.last_actor_club_id && offer.last_actor_club_id !== myClubId ? myClubId : null)
      : rejected.actor_club_id
        ?? (rejected.payload?.reason === "player_signed_elsewhere" ? offer.to_club_id : null);
    const mine = !!myClubId && rejecter === myClubId;
    return {
      ...base, tone: "closed", overline: "Rejected", meta: formatDate(offer.last_action_at), body: closedBody,
      headline: !side ? "This offer was rejected"
        : mine ? `You rejected ${other}'s ${amount} offer` : `${Other} rejected your ${amount} offer`,
    };
  }
  if (offer.status === "WITHDRAWN") {
    return {
      ...base, tone: "closed", overline: "Withdrawn", meta: formatDate(offer.last_action_at), body: closedBody,
      headline: side === "buyer" ? `You withdrew your ${amount} offer`
        : side === "seller" ? `${Other} withdrew their ${amount} offer` : "This offer was withdrawn",
    };
  }
  if (offer.status === "EXPIRED" && offer.events?.some((e) => e.payload?.reason === "contract_ended")) {
    return {
      ...base, tone: "closed", overline: "Closed", meta: formatDate(offer.last_action_at), body: closedBody,
      headline: "His contract ended, so this offer closed",
    };
  }
  if (offer.status === "EXPIRED") {
    return {
      ...base, tone: "closed", overline: "Expired", meta: offer.expires_at ? formatDate(offer.expires_at) : undefined,
      body: closedBody, headline: "This offer expired without an answer",
    };
  }

  // 5: open, not a party.
  if (!side) {
    return {
      ...base, tone: "info", overline: offerStatusLabel(offer.status),
      headline: `${cap(buyerLabel(offer, "A club"))} offered ${amount} for ${P}`,
    };
  }

  const deadline = deadlineText(card?.expires_at ?? offer.expires_at, now);

  // 5a: our acceptance is waiting on an approver at our club. Nothing else
  // to do here until they decide; the other club isn't told.
  if (offer.pending_approval) {
    const pa = offer.pending_approval;
    const lapses = deadlineText(pa.expires_at, now);
    return {
      ...base, tone: "hold", overline: "Waiting for approval", meta: `since ${formatDate(pa.requested_at)}`,
      headline: `Accepting ${amount} is waiting for approval`,
      body: `${pa.requested_by ?? "Someone at your club"} accepted it. It goes ahead when an approver at your club agrees` +
        (lapses ? `, and lapses ${lapses.text} if no one decides.` : "."),
      secondary: { kind: "view-approvals", label: "Open approvals" },
    };
  }

  // 6–7: their move was last, so it's ours.
  if (viewer.isMyTurn) {
    const theirs = lastMove(offer, (e) => !myClubId || e.actor_club_id !== myClubId);
    const kind = theirs?.event_type ?? "SENT";
    const headline = loan
      ? kind === "COUNTERED" ? `${Other} countered the loan terms`
        : kind === "IMPROVED" ? `${Other} improved the loan terms`
        : `${Other} offered to take ${P} on loan`
      : kind === "COUNTERED" ? `${Other} countered at ${amount}`
        : kind === "IMPROVED" ? `${Other} raised their offer to ${amount}`
        : `${Other} bid ${amount} for ${P}`;

    if (!viewer.canWrite) {
      return {
        ...base, tone: "info", overline: "Your club's move", headline,
        body: card?.disabled_reason ?? "Your role can see offers but can't answer them.",
      };
    }

    const body: string[] = [];
    if (side === "seller" && viewer.standing) body.push(viewer.standing.sentence);
    // The gap to the seller's own figure: its asking price where it listed
    // one (the number the market saw), else its private valuation. Both are
    // the selling club's alone (§9): never read for the buyer.
    const asking = side === "seller" ? card?.your_asking_price ?? null : null;
    const val = side === "seller" ? card?.your_valuation ?? null : null;
    const [mark, word] = asking != null ? [asking, "asking price"] : [val, "valuation"];
    if (!loan && mark != null && offer.fee_amount != null) {
      const fee = Number(offer.fee_amount);
      body.push(fee < mark
        ? `That's ${formatCompact(mark - fee)} under your ${formatCompact(mark)} ${word}.`
        : `That's at or above your ${formatCompact(mark)} ${word}.`);
    }
    if (loan) {
      const purchase = offer.obligation_to_buy && offer.option_to_buy != null
        ? `If you accept, he transfers permanently for ${formatCompact(Number(offer.option_to_buy))} when the loan ends` +
          (offer.obligation_conditions ? `, conditional on: ${offer.obligation_conditions}.` : ".")
        : loanPurchaseSentence(offer, other, formatCompact);
      if (purchase) body.push(purchase);
    }

    const change = lastChange(offer);
    const changes = change && change.actorClubId !== myClubId ? change.changes : [];
    const accept: OfferAction = {
      kind: "accept",
      label: loan ? "Accept the loan" : `Accept ${formatCurrency(Number(offer.fee_amount ?? 0))}`,
      highlight: viewer.pushAction === "accept" || undefined,
    };
    const counter: OfferAction = { kind: "counter", label: "Counter" };
    // With a better bid elsewhere, taking this one isn't the obvious answer.
    // Someone who pressed Accept on the notification has already chosen.
    const counterFirst = side === "seller" && !loan && !!viewer.standing?.outbid && viewer.pushAction !== "accept";

    return {
      tone: "you", overline: "Your move",
      meta: deadline ? (deadline.text === "deadline passed" ? deadline.text : `reply by ${deadline.text}`) : undefined,
      headline, body: body.join(" ") || undefined, changes,
      primary: counterFirst ? counter : accept,
      secondary: counterFirst ? accept : counter,
      tertiary: { kind: "reject", label: "Reject this offer" },
    };
  }

  // 8: waiting on them.
  const mine = lastMove(offer, (e) => !!myClubId && e.actor_club_id === myClubId);
  const kind = mine?.event_type ?? "SENT";
  const headline = kind === "COUNTERED" ? `${Other} are considering your ${amount} counter`
    : kind === "IMPROVED" ? `${Other} are considering your raised ${amount} offer`
    : `${Other} are considering your ${amount} offer`;
  const since = new Date(offer.last_action_at);
  const days = Math.floor((now.getTime() - since.getTime()) / DAY);
  const canRaise = side === "buyer" && viewer.canWrite;
  const body = [
    side === "buyer" ? viewer.ranking?.sentence ?? null : null,
    canRaise ? "You can raise it now or wait for their answer." : null,
  ].filter(Boolean).join(" ");
  return {
    ...base, tone: "wait", overline: `Waiting on ${other}`,
    meta: days >= 1 ? `${days} day${days === 1 ? "" : "s"}` : `since ${time(since)}`,
    headline, body: body || undefined,
    secondary: canRaise ? { kind: "raise", label: "Raise your offer" }
      : side === "seller" ? { kind: "open-messages", label: `Message ${other}` }
      : undefined,
  };
}
