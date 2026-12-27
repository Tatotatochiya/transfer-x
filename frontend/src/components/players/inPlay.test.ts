import { describe, expect, it } from "vitest";
import { byUrgency, describeCard, inPlayFromBoard } from "./inPlay";
import type { BoardCard, BoardOther } from "../board/types";

const card = (over: Partial<BoardCard> = {}): BoardCard => ({
  key: "SELLING:p", side: "SELLING", column: "offers", kind: "offer", entity_id: "o1", player_id: "p", player_name: "P",
  player_position: "MID", counterparty: "Brentford", amount: "18000000", detail: "Offer received · your move", whose_move: "your",
  deadline: "2027-01-03T00:00:00Z", link: "/offers/o1", updated_at: null, others: 0, ...over,
});
const other = (over: Partial<BoardOther> = {}): BoardOther => ({
  kind: "offer", entity_id: "o2", counterparty: "Spurs", amount: "33500000", detail: "", whose_move: "your",
  deadline: "2027-01-02T00:00:00Z", link: "/offers/o2", ...over,
});
const text = (over: Partial<BoardCard>) => describeCard(card(over)).text;

describe("describeCard", () => {
  it("says who bid what, with our time to answer", () => {
    expect(describeCard(card())).toEqual({ text: "Brentford bid £18M", link: "/offers/o1", yourMove: true, deadline: "2027-01-03T00:00:00Z" });
    expect(text({ counterparty: null })).toBe("A club bid £18M");
  });

  it("groups several bids: the best one's link, the soonest deadline", () => {
    expect(describeCard(card({ other_items: [other()] }))).toEqual({
      text: "2 bids, best £33.5M", link: "/offers/o2", yourMove: true, deadline: "2027-01-02T00:00:00Z", first: true,
    });
  });

  it("names no best when one of them is a loan", () => {
    expect(text({ other_items: [other({ is_loan: true, amount: "50000000" })] })).toBe("2 bids");
  });

  it("only counts the bids waiting on us", () => {
    expect(text({ other_items: [other({ whose_move: "their" })] })).toBe("Brentford bid £18M");
    expect(describeCard(card({ whose_move: "their" }))).toMatchObject({ text: "Brentford deciding on £18M", yourMove: false });
    expect(text({ whose_move: "their", other_items: [other({ whose_move: "their" })] })).toBe("2 clubs deciding");
  });

  it("says when a bid is a loan", () => {
    expect(text({ is_loan: true, amount: 2_000_000 })).toBe("Brentford bid £2M to loan him");
    expect(text({ is_loan: true, amount: null })).toBe("Brentford asked to loan him");
  });

  it("puts an enquiry to answer before an offer they're deciding on", () => {
    const asked = other({ kind: "enquiry", amount: null, link: "/enquiries/e" });
    expect(describeCard(card({ whose_move: "their", other_items: [asked] }))).toMatchObject({ text: "Spurs is waiting for your reply", link: "/enquiries/e", yourMove: true });
  });

  it.each([
    ["Personal terms", "their", "Personal terms with Brentford"],
    ["Paperwork · waiting on Brentford", "their", "Paperwork with Brentford"],
    ["You: sign the transfer agreement", "your", "Sign the transfer agreement with Brentford"],
    ["Completes when the window opens", "neither", "Completes when the window opens"],
  ] as const)("a deal at %s", (detail, whose_move, expected) => {
    expect(describeCard(card({ kind: "deal", detail, whose_move }))).toMatchObject({ text: expected, yourMove: whose_move === "your" });
  });

  it("keeps the listing's id when he's only listed", () => {
    expect(describeCard(card({ kind: "listing", entity_id: "s1", amount: 15_000_000, whose_move: "neither", link: "/sales/s1" })))
      .toEqual({ text: "Listed at £15M", link: "/sales/s1", yourMove: false, listingId: "s1" });
  });
});

describe("inPlayFromBoard", () => {
  it("leaves completed transfers out", () => {
    expect(inPlayFromBoard([{ key: "done", cards: [card({ kind: "deal" })] }]).size).toBe(0);
  });
});

describe("byUrgency", () => {
  it("is ours by deadline, then theirs, then only listed", () => {
    const rows = [
      { text: "listed", yourMove: false, listingId: "s" }, { text: "theirs", yourMove: false },
      { text: "no date", yourMove: true }, { text: "later", yourMove: true, deadline: "2027-02-01" }, { text: "soon", yourMove: true, deadline: "2027-01-01" },
    ];
    expect(rows.sort(byUrgency).map((r) => r.text)).toEqual(["soon", "later", "no date", "theirs", "listed"]);
  });
});
