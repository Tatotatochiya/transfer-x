import { describe, expect, it } from "vitest";
import type { ActiveDealStub } from "../types/api";
import type { PlayerBids } from "./playerBids";
import { playerSituation, type MyOpenOffer, type SituationInput } from "./playerSituation";

const ME = "my-club";

function input(over: Partial<SituationInput> = {}): SituationInput {
  return {
    playerId: "p1", isAuthenticated: true, isAgent: false, isPlayerAccount: false, isMyPlayer: false,
    canList: false, listingsKnown: false, listingId: undefined, isOffPlatform: false, isFreeAgentPlayer: false,
    inPreContractWindow: false, canMarketWrite: true, activeDeal: null, myClubId: ME, contractEndDate: null,
    clubName: "Chelsea", parentClubName: null, onLoanToUs: false, hasReleaseClause: false, ...over,
  };
}

const deal = (buyer: string, seller: string): ActiveDealStub => ({
  id: "d1", status: "IN_PROGRESS", stage: "PAPERWORK", agreed_fee: 1, completed_at: null,
  buyer_club: { id: buyer, name: buyer === ME ? "Us FC" : "Arsenal" } as ActiveDealStub["buyer_club"],
  seller_club: { id: seller, name: seller === ME ? "Us FC" : "Chelsea" } as ActiveDealStub["seller_club"],
});

const offer = (over: Partial<MyOpenOffer> = {}): MyOpenOffer => ({
  id: "o7", amount: "£30M", yours: null, isLoan: false, expiresAt: null, otherName: "Chelsea", isMyTurn: false, ...over,
});
const bids = (over: Partial<PlayerBids> = {}): PlayerBids => ({
  count: 3, yourMove: 3, deadline: "2026-12-26T12:00:00Z", openId: "o1", best: { amount: 33_500_000, club: "Tottenham" }, only: null, ...over,
});
const LISTED = { asking: 31_000_000, loanOnly: false };
const OURS = { isMyPlayer: true, canList: true, listingsKnown: true };

const ALL = ["compare", "ask-transferx", "view-club"];

describe("playerSituation: one row per situation", () => {
  it.each([
    [1, { isAuthenticated: false }, "Sign in to make an offer", undefined],
    [2, { isAgent: true }, undefined, undefined],
    [2, { isPlayerAccount: true }, undefined, undefined],
    [3, { isMyPlayer: true, canList: true, listingsKnown: true }, "List for sale", undefined],
    [4, { isMyPlayer: true, canList: true, listingsKnown: true, listingId: "s9" }, "View listing", undefined],
    [5, { isMyPlayer: true, canList: true, listingsKnown: false }, undefined, undefined],
    [6, { activeDeal: deal(ME, "chelsea") }, "View the deal", undefined],
    [7, { activeDeal: deal("arsenal", "chelsea") }, undefined, undefined],
    [8, { isOffPlatform: true, clubName: "Hamburger SV" }, undefined, undefined],
    [9, { canMarketWrite: false }, undefined, undefined],
    [10, { isFreeAgentPlayer: true, clubName: null }, "Sign him", undefined],
    [11, { inPreContractWindow: true, contractEndDate: "2027-06-30" }, "Make an offer", "Offer a pre-contract"],
    [12, {}, "Make an offer", "Ask his club"],
  ] as [number, Partial<SituationInput>, string | undefined, string | undefined][])(
    "row %i", (row, over, primary, secondary) => {
      const s = playerSituation(input(over));
      expect(s.row).toBe(row);
      expect(s.primary?.label).toBe(primary);
      expect(s.secondary?.label).toBe(secondary);
    },
  );

  it("links where it should", () => {
    expect(playerSituation(input({ isAuthenticated: false })).primary?.to).toBe("/login");
    expect(playerSituation(input()).primary?.to).toBe("/offers/new?player_id=p1");
    expect(playerSituation(input({ isMyPlayer: true, canList: true, listingsKnown: true, listingId: "s9" })).primary?.to).toBe("/sales/s9");
    expect(playerSituation(input({ activeDeal: deal(ME, "chelsea") })).primary?.to).toBe("/deals/d1");
  });

  it("More holds the right items per row", () => {
    expect(playerSituation(input({ isAuthenticated: false })).more).toEqual([]);
    expect(playerSituation(input({ isAgent: true })).more).toEqual(["view-club"]);
    expect(playerSituation(input({ isMyPlayer: true, canList: true, listingsKnown: true })).more).toEqual(["compare", "ask-transferx"]);
    expect(playerSituation(input()).more).toEqual(ALL);
    expect(playerSituation(input({ isFreeAgentPlayer: true, clubName: null })).more).toEqual(["compare", "ask-transferx"]);
  });

  it("the sentences", () => {
    expect(playerSituation(input({ isOffPlatform: true, clubName: "Hamburger SV" })).note?.text)
      .toBe("Hamburger SV is not on TransferEx, so an offer could not be answered. Shortlist him to follow his form and contract.");
    expect(playerSituation(input({ canMarketWrite: false })).note?.text)
      .toBe("Your role can't send offers. Ask your club's owner or sporting director.");
    expect(playerSituation(input({ isFreeAgentPlayer: true })).note?.text)
      .toBe("Free agent. There's no fee: you agree his wage and contract.");
    expect(playerSituation(input({ inPreContractWindow: true, contractEndDate: "2027-06-30" })).note?.text)
      .toBe("His contract ends 30 Jun 2027. You can agree a free move for then, or buy him now.");
    expect(playerSituation(input()).note).toBeUndefined();
  });
});

describe("playerSituation: extras", () => {
  it("pre-contract with a release clause: the clause and Ask his club in More", () => {
    const s = playerSituation(input({ inPreContractWindow: true, contractEndDate: "2027-06-30", hasReleaseClause: true }));
    expect(s.more).toEqual(["ask-club", ...ALL, "release-clause"]);
  });

  it("a release clause is never the primary, and goes last in More", () => {
    const s = playerSituation(input({ hasReleaseClause: true }));
    expect(s.primary?.key).toBe("make-offer");
    expect(s.more[s.more.length - 1]).toBe("release-clause");
  });

  it("a loaned-in player: row 5 with the loan note", () => {
    const s = playerSituation(input({ isMyPlayer: true, onLoanToUs: true, parentClubName: "Brighton" }));
    expect(s.row).toBe(5);
    expect(s.primary).toBeUndefined();
    expect(s.note?.text).toBe("He's on loan to you from Brighton. Only Brighton can sell him.");
  });

  it("a deal where the viewer is the seller: row 6, naming the buyer and the stage", () => {
    const s = playerSituation(input({ isMyPlayer: true, canList: true, listingsKnown: true, activeDeal: deal("arsenal", ME) }));
    expect(s.row).toBe(6);
    expect(s.note).toEqual({ tone: "info", text: "Your deal with Arsenal is at paperwork. New offers are paused until it finishes or falls through." });
  });

  it("a deal where the viewer is neither club: row 7, the banner and no link", () => {
    const s = playerSituation(input({ activeDeal: deal("arsenal", "chelsea") }));
    expect(s.row).toBe(7);
    expect(s.dealBanner).toBe(true);
    expect(s.primary).toBeUndefined();
    expect(JSON.stringify(s)).not.toContain("/deals/");
  });

  it("a player on loan elsewhere: ask the parent club", () => {
    const s = playerSituation(input({ parentClubName: "Brighton" }));
    expect(s.secondary).toEqual({ key: "ask-club", label: "Ask Brighton" });
  });

  it("at a club off TransferEx, a club can ask TransferEx to bring them in, once", () => {
    const ask = playerSituation(input({ isOffPlatform: true, clubName: "Wigan Athletic", canBringIn: true }));
    expect(ask.row).toBe(8);
    expect(ask.primary).toEqual({ key: "bring-in", label: "Ask TransferEx to bring them in" });
    expect(ask.note?.text).toContain("Ask us to bring them in");

    const asked = playerSituation(input({ isOffPlatform: true, clubName: "Wigan Athletic", canBringIn: true, bringInRequestedAt: "2026-11-29T10:00:00Z" }));
    expect(asked.primary).toBeUndefined();
    expect(asked.note).toEqual({ tone: "info", text: expect.stringMatching(/^You asked TransferEx to bring Wigan Athletic in on /) });

    // A role that can't trade, or a signed-out visitor, isn't offered it.
    expect(playerSituation(input({ isOffPlatform: true, canBringIn: true, canMarketWrite: false })).primary).toBeUndefined();
    expect(playerSituation(input({ isOffPlatform: true, canBringIn: true, isAuthenticated: false })).primary).toBeUndefined();
  });

  it("signed out, at a club off TransferEx: no primary", () => {
    const s = playerSituation(input({ isAuthenticated: false, isOffPlatform: true }));
    expect(s.row).toBe(8);
    expect(s.primary).toBeUndefined();
    expect(s.more).toEqual(["compare", "view-club"]);
  });

  it("a completed deal changes nothing", () => {
    const done = { ...deal(ME, "chelsea"), status: "COMPLETED" } as ActiveDealStub;
    expect(playerSituation(input({ activeDeal: done })).row).toBe(12);
  });

});

describe("playerSituation: the panel", () => {
  it("your offer with them: no primary, and View your offer beside it", () => {
    const s = playerSituation(input({ myOffer: offer(), listing: LISTED }));
    expect(s.panel).toMatchObject({ kind: "my-offer" });
    expect(s.primary).toBeUndefined();
    expect(s.secondary).toEqual({ key: "view-offer", label: "View your offer", to: "/offers/o7" });
    expect(s.note).toBeUndefined();
    expect(s.more).toEqual(["ask-club", ...ALL]);
  });

  it("they countered: Respond, and nothing beside it", () => {
    const s = playerSituation(input({ myOffer: offer({ amount: "£34M", yours: "£30M", isMyTurn: true }) }));
    expect(s.primary).toEqual({ key: "view-offer", label: "Respond", to: "/offers/o7" });
    expect(s.secondary).toBeUndefined();
  });

  it("an open offer in the pre-contract window keeps the pre-contract in More", () => {
    const s = playerSituation(input({ inPreContractWindow: true, contractEndDate: "2027-06-30", hasReleaseClause: true, myOffer: offer() }));
    expect(s.more).toEqual(["ask-club", ...ALL, "pre-contract", "release-clause"]);
  });

  it("listed: that you can buy him, with the same buttons as before", () => {
    const s = playerSituation(input({ listing: LISTED }));
    expect(s.panel).toEqual({ kind: "listed", club: "Chelsea", ...LISTED });
    expect([s.primary?.label, s.secondary?.label]).toEqual(["Make an offer", "Ask his club"]);
    // On loan, it's the club that owns him who is asking.
    expect(playerSituation(input({ listing: LISTED, parentClubName: "Brighton" })).panel).toMatchObject({ club: "Brighton" });
  });

  it("listed, but not to someone who can't buy him", () => {
    for (const over of [{ isAgent: true }, { isPlayerAccount: true }, { canMarketWrite: false }, { isAuthenticated: false }, OURS]) {
      expect(playerSituation(input({ listing: LISTED, ...over })).panel).toBeUndefined();
    }
  });

  it("bids for your player: compare them, and listing him sits beside it", () => {
    const s = playerSituation(input({ ...OURS, bids: bids() }));
    expect(s.panel).toMatchObject({ kind: "bids", canAnswer: true });
    expect(s.primary).toEqual({ key: "compare-offers", label: "Compare offers", to: "/offers/o1" });
    expect(s.secondary?.key).toBe("list");
    expect(playerSituation(input({ ...OURS, listingId: "s9", bids: bids() })).secondary?.key).toBe("view-listing");
  });

  it("one bid has nothing to compare", () => {
    const only = { club: "Tottenham", loan: false, amount: "£30M", asked: null };
    const label = (over: Partial<SituationInput>, b: Partial<PlayerBids> = {}) =>
      playerSituation(input({ ...OURS, bids: bids({ count: 1, yourMove: 1, only, ...b }), ...over })).primary?.label;
    expect(label({})).toBe("Respond");
    expect(label({}, { yourMove: 0 })).toBe("View the offer");
    expect(label({ canMarketWrite: false })).toBe("View the offer");
  });

  it("only the first applies, and what it hides is still said", () => {
    const talks = (buyer: string, seller: string): ActiveDealStub => ({ ...deal(buyer, seller), stage: "PERSONAL_TERMS", blocks_offers: false });
    const own = playerSituation(input({ ...OURS, bids: bids(), activeDeal: talks("arsenal", ME) }));
    expect(own.panel?.kind).toBe("bids");
    expect(own.note?.text).toBe("Arsenal are in pre-contract talks with him. You can still sell him until he agrees terms.");

    const both = playerSituation(input({ activeDeal: talks(ME, "chelsea"), myOffer: offer({ isMyTurn: true }), listing: LISTED }));
    expect(both.panel?.kind).toBe("my-offer");
    expect([both.primary?.label, both.secondary?.label]).toEqual(["Respond", "View the deal"]);
    expect(both.note?.text).toContain("also in talks with him");
    expect(playerSituation(input({ activeDeal: talks(ME, "chelsea"), listing: LISTED })).panel?.kind).toBe("your-talks");
  });

  it("a deal running, or a role that can't trade, keeps its sentence and no panel", () => {
    const running = playerSituation(input({ ...OURS, bids: bids(), activeDeal: deal("arsenal", ME) }));
    expect([running.panel, running.primary?.key]).toEqual([undefined, "view-deal"]);
    const readOnly = playerSituation(input({ canMarketWrite: false, myOffer: offer() }));
    expect([readOnly.panel, readOnly.row]).toEqual([undefined, 9]);
  });
});


describe("playerSituation: a confirmed deal waiting to complete", () => {
  it("still counts: his club gets the deal, not a listing", () => {
    const confirmed = { ...deal("arsenal", ME), status: "PENDING_COMPLETION", stage: "CONFIRMED" } as ActiveDealStub;
    const s = playerSituation(input({ isMyPlayer: true, canList: true, listingsKnown: true, activeDeal: confirmed }));
    expect(s.primary).toMatchObject({ key: "view-deal", label: "View the deal", to: "/deals/d1" });
    expect(s.row).toBe(6);
  });

  describe("pre-contract talks he hasn't agreed", () => {
    const talks = (buyer: string, seller: string): ActiveDealStub =>
      ({ ...deal(buyer, seller), stage: "PERSONAL_TERMS", blocks_offers: false });

    it("his own club can still list him, and is told who is talking to him", () => {
      const s = playerSituation(input({ isMyPlayer: true, canList: true, listingsKnown: true, activeDeal: talks("arsenal", ME) }));
      expect(s.primary?.key).toBe("list");
      expect(s.panel).toEqual({ kind: "their-talks", club: "Arsenal" });
      expect(s.note).toBeUndefined();
    });

    it("the club in talks opens its deal, and isn't told offers are paused", () => {
      const s = playerSituation(input({ activeDeal: talks(ME, "chelsea") }));
      expect(s.primary?.to).toBe("/deals/d1");
      expect(s.panel).toEqual({ kind: "your-talks" });
      expect(s.note).toBeUndefined();
    });

    it("anyone else carries on as usual", () => {
      const s = playerSituation(input({ activeDeal: talks("arsenal", "chelsea") }));
      expect(s.row).toBe(12);
      expect(s.dealBanner).toBe(false);
      expect(s.panel).toBeUndefined();
      expect(JSON.stringify(s)).not.toContain("Arsenal");
    });
  });
});
