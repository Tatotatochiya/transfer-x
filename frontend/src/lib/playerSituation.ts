import type { ActiveDealStub } from "../types/api";
import type { DealStage } from "../types/enums";
import { dealStageLabel } from "./badges";
import { formatDate } from "./utils";
import { blocksOffers, isOpenDeal } from "./openDeal";
import type { PlayerBids } from "./playerBids";

/**
 * What the player page offers, by the player's situation (player-actions §4):
 * at most one primary action (the page's only blue button), one secondary, a
 * sentence when something is blocked, and the More menu's items. Pure: the
 * page passes in the flags it already computes, with their existing meaning;
 * this only decides where and how each action shows, never whether it is
 * allowed. The first matching row wins.
 */

export type ActionKey = "sign-in" | "list" | "view-listing" | "view-deal" | "view-offer" | "compare-offers" | "sign-free-agent" | "make-offer" | "pre-contract" | "ask-club" | "bring-in";
export type MoreKey = "ask-club" | "compare" | "ask-transferx" | "view-club" | "pre-contract" | "release-clause";

export interface SituationAction {
  key: ActionKey;
  label: string;
  /** A link; otherwise the page runs its handler for `key`. */
  to?: string;
}

/**
 * What's happening with him, said in a panel under the header (app-refresh
 * 8.1). At most one: your move, then your offer with them, then talks, then
 * that he's listed. PlayerStatusPanel writes the words.
 */
export type SituationPanel =
  | { kind: "bids"; bids: PlayerBids; canAnswer: boolean }
  | { kind: "my-offer"; offer: MyOpenOffer }
  | { kind: "their-talks"; club: string | null }
  | { kind: "your-talks" }
  | { kind: "listed"; club: string | null; asking: number | null; loanOnly: boolean };

export interface PlayerSituation {
  /** The §4 row, for tests and debugging. */
  row: number;
  /** With one, it holds the primary and secondary; the header doesn't. */
  panel?: SituationPanel;
  primary?: SituationAction;
  secondary?: SituationAction;
  note?: { text: string; tone: "neutral" | "info" };
  more: MoreKey[];
  /** "Ask his club", or "Ask {parent club}" for a player on loan. */
  askLabel: string;
  /** Today's "Transfer in progress" banner, for a deal the viewer isn't on. */
  dealBanner: boolean;
}

export interface SituationInput {
  playerId: string;
  isAuthenticated: boolean;
  isAgent: boolean;
  isPlayerAccount: boolean;
  isMyPlayer: boolean;
  canList: boolean;
  listingsKnown: boolean;
  listingId?: string;
  isOffPlatform: boolean;
  isFreeAgentPlayer: boolean;
  inPreContractWindow: boolean;
  canMarketWrite: boolean;
  activeDeal: ActiveDealStub | null | undefined;
  myClubId?: string;
  contractEndDate: string | null;
  /** His club or world team, for "View {club}" and the off-platform sentence. */
  clubName: string | null;
  /** The club that owns him while he's on loan. */
  parentClubName: string | null;
  /** On loan to the viewer's club (in our squad, not ours to sell). */
  onLoanToUs: boolean;
  hasReleaseClause: boolean;
  /** The viewer's club's open offer for him, when it has one (one per club). */
  myOffer?: MyOpenOffer | null;
  /** The open offers for him, when he's the viewer's player. */
  bids?: PlayerBids | null;
  /** His open listing's terms, when this viewer may see them. */
  listing?: { asking: number | null; loanOnly: boolean } | null;
  /** At an outside club we know: the viewer's club may ask TransferEx to bring it in. */
  canBringIn?: boolean;
  /** Set when an EXTERNAL player's real-world club is already playable on TransferEx. */
  onPlatformClubId?: string | null;
  /** When the viewer's club asked TransferEx to bring his outside club in. */
  bringInRequestedAt?: string | null;
}

export interface MyOpenOffer {
  id: string;
  /** What's on the table: "£30M", or "£450K loan fee". */
  amount: string;
  /** What the viewer's club last offered, when they've been countered. */
  yours: string | null;
  isLoan: boolean;
  expiresAt: string | null;
  /** The club it's with, masked or not as the offer page shows it. */
  otherName: string;
  /** They countered: it's the viewer's club's move. */
  isMyTurn: boolean;
}

export function playerSituation(i: SituationInput): PlayerSituation {
  const askLabel = i.parentClubName ? `Ask ${i.parentClubName}` : "Ask his club";
  const ask: SituationAction = { key: "ask-club", label: askLabel };
  const makeOffer: SituationAction = { key: "make-offer", label: "Make an offer", to: `/offers/new?player_id=${i.playerId}` };
  // A club has one open offer per player, so with one the button opens it
  // (a second would be refused) and the panel says where it stands.
  const offer = i.canMarketWrite ? i.myOffer ?? null : null;
  const openOffer: SituationAction | undefined = offer
    ? { key: "view-offer", label: offer.isMyTurn ? "Respond" : "View your offer", to: `/offers/${offer.id}` }
    : undefined;
  const offerPanel: SituationPanel | undefined = offer ? { kind: "my-offer", offer } : undefined;
  const askTransferX = i.isAuthenticated && !i.isAgent && !i.isPlayerAccount;
  // Compare and "Ask TransferEx", then "View {club}" where there is one.
  const base = (withClub: boolean): MoreKey[] => [
    "compare",
    ...(askTransferX ? (["ask-transferx"] as MoreKey[]) : []),
    ...(withClub && i.clubName ? (["view-club"] as MoreKey[]) : []),
  ];
  const out = (row: number, s: Partial<PlayerSituation>): PlayerSituation =>
    ({ row, more: [], askLabel, dealBanner: false, ...s });

  // 1. Signed out (a player at a club off TransferEx gets row 8's sentence).
  if (!i.isAuthenticated && !i.isOffPlatform) {
    return out(1, { primary: { key: "sign-in", label: "Sign in to make an offer", to: "/login" } });
  }
  // 2. Agents and players: nothing to do here but look.
  if (i.isAgent || i.isPlayerAccount) return out(2, { more: i.clubName ? ["view-club"] : [] });

  // 6–7. A deal in progress pauses everything else. Checked before the
  // own-player rows, so a listing isn't offered while one runs (as today).
  const open = isOpenDeal(i.activeDeal) ? i.activeDeal : null;
  // Free-agent and pre-contract talks he hasn't agreed don't pause anything.
  // The club in them sees its deal; his own club can still list him, and is
  // told; other clubs aren't told and carry on as usual.
  const talks = open && !blocksOffers(open) ? open : null;
  if (talks && i.myClubId && i.myClubId === talks.buyer_club?.id) {
    const viewDeal: SituationAction = { key: "view-deal", label: "View the deal", to: `/deals/${talks.id}` };
    // An open offer to his club comes first; the talks are then a sentence.
    if (offer) {
      return out(6, {
        primary: offer.isMyTurn ? openOffer : viewDeal,
        secondary: offer.isMyTurn ? viewDeal : openOffer,
        panel: offerPanel,
        note: { tone: "info", text: "You're also in talks with him about a free move. Other clubs can still approach him until he agrees terms." },
        more: base(!i.isMyPlayer),
      });
    }
    return out(6, { primary: viewDeal, panel: { kind: "your-talks" }, more: base(!i.isMyPlayer) });
  }
  const deal = talks ? null : open;
  if (deal) {
    const buyer = deal.buyer_club?.id;
    const seller = deal.seller_club?.id;
    const party = !!i.myClubId && (i.myClubId === buyer || i.myClubId === seller);
    if (party) {
      const other = (i.myClubId === buyer ? deal.seller_club?.name : deal.buyer_club?.name) ?? "the other club";
      const stage = deal.stage ? dealStageLabel(deal.stage as DealStage).toLowerCase() : null;
      return out(6, {
        primary: { key: "view-deal", label: "View the deal", to: `/deals/${deal.id}` },
        note: {
          tone: "info",
          text: `Your deal with ${other} is${stage ? ` at ${stage}` : " in progress"}. New offers are paused until it finishes or falls through.`,
        },
        more: base(!i.isMyPlayer),
      });
    }
    // Not on the deal: today's banner says it, with no link to a deal they can't open.
    return out(7, { dealBanner: true, more: base(!i.isMyPlayer) });
  }

  // 3–5. His own club. Bids come before everything else to do with him, and
  // listing him then sits beside them.
  if (i.isMyPlayer) {
    const known = i.canList && i.listingsKnown;
    const list: SituationAction | undefined = !known ? undefined
      : i.listingId ? { key: "view-listing", label: "View listing", to: `/sales/${i.listingId}` }
      : { key: "list", label: "List for sale" };
    const row = !known ? 5 : i.listingId ? 4 : 3;
    const talksClub = talks ? talks.buyer_club?.name ?? null : null;
    const onLoanHere = i.onLoanToUs && i.parentClubName
      ? { tone: "neutral" as const, text: `He's on loan to you from ${i.parentClubName}. Only ${i.parentClubName} can sell him.` }
      : undefined;
    if (i.bids && !i.onLoanToUs) {
      const { bids } = i;
      const label = bids.count > 1 ? "Compare offers" : bids.yourMove && i.canMarketWrite ? "Respond" : "View the offer";
      return out(row, {
        primary: { key: "compare-offers", label, to: `/offers/${bids.openId}` },
        secondary: list,
        panel: { kind: "bids", bids, canAnswer: i.canMarketWrite },
        note: talks
          ? { tone: "info", text: `${talksClub ? `${talksClub} are` : "Another club is"} in pre-contract talks with him. You can still sell him until he agrees terms.` }
          : undefined,
        more: base(false),
      });
    }
    return out(row, {
      primary: list,
      panel: talks ? { kind: "their-talks", club: talksClub } : undefined,
      note: onLoanHere,
      more: base(false),
    });
  }

  // 8. At a club outside TransferEx: an offer could never be answered. A
  // club can ask TransferEx to bring it in (world/bring_in.py), once.
  if (i.isOffPlatform) {
    const club = i.clubName ?? "His club";
    if (i.onPlatformClubId) {
      const isOwnClub = !!i.myClubId && i.myClubId === i.onPlatformClubId;
      return out(8, {
        note: {
          tone: "info",
          text: isOwnClub
            ? "He is listed with your club in external data, but isn't registered in your TransferEx squad yet. Contact TransferEx staff to confirm his registration."
            : `He is listed with ${club} in external data, but isn't registered in ${club}'s TransferEx squad yet. Shortlist him to follow his form and contract.`,
        },
        more: base(true),
      });
    }
    if (i.bringInRequestedAt) {
      return out(8, {
        note: {
          tone: "info",
          text: `You asked TransferEx to bring ${club} in on ${formatDate(i.bringInRequestedAt)}. Shortlist him to follow his form and contract.`,
        },
        more: base(true),
      });
    }
    const canAsk = i.isAuthenticated && !!i.canBringIn && i.canMarketWrite;
    return out(8, {
      primary: canAsk ? { key: "bring-in", label: "Ask TransferEx to bring them in" } : undefined,
      note: {
        tone: "neutral",
        text: canAsk
          ? `${club} is not on TransferEx, so an offer could not be answered. Ask us to bring them in, or shortlist him to follow his form and contract.`
          : `${club} is not on TransferEx, so an offer could not be answered. Shortlist him to follow his form and contract.`,
      },
      more: base(true),
    });
  }
  // 9. A role that can't trade sees why, not a disabled button.
  if (!i.canMarketWrite) {
    return out(9, { note: { tone: "neutral", text: "Your role can't send offers. Ask your club's owner or sporting director." }, more: base(true) });
  }
  // 10. A free agent: sign him directly.
  if (i.isFreeAgentPlayer) {
    return out(10, {
      primary: { key: "sign-free-agent", label: "Sign him" },
      note: { tone: "neutral", text: "Free agent. There's no fee: you agree his wage and contract." },
      more: base(true),
    });
  }
  const clause: MoreKey[] = i.hasReleaseClause ? ["release-clause"] : [];
  // 11–12 with an offer open: it comes first, and asking his club or a free
  // move wait in More.
  if (offer) {
    return out(i.inPreContractWindow ? 11 : 12, {
      primary: offer.isMyTurn ? openOffer : undefined,
      secondary: offer.isMyTurn ? undefined : openOffer,
      panel: offerPanel,
      more: ["ask-club", ...base(true), ...(i.inPreContractWindow ? (["pre-contract"] as MoreKey[]) : []), ...clause],
    });
  }
  const listed: SituationPanel | undefined = i.listing
    ? { kind: "listed", club: i.parentClubName ?? i.clubName, ...i.listing }
    : undefined;
  // 11. Contract ending within six months: buy now, or agree a free move.
  if (i.inPreContractWindow) {
    return out(11, {
      primary: makeOffer,
      secondary: { key: "pre-contract", label: "Offer a pre-contract" },
      panel: listed,
      note: i.contractEndDate
        ? { tone: "neutral", text: `His contract ends ${formatDate(i.contractEndDate)}. You can agree a free move for then, or buy him now.` }
        : undefined,
      more: ["ask-club", ...base(true), ...clause],
    });
  }
  // 12. Everything else: make an offer, or ask first.
  return out(12, { primary: makeOffer, secondary: ask, panel: listed, more: [...base(true), ...clause] });
}
