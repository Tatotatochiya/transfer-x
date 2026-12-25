import { describe, expect, it } from "vitest";
import { groupWaiting, normaliseLink, progressStatus, transfersForCard } from "./transfers";
import type { Board, BoardCard } from "../board/types";
import type { DashboardItem } from "../../types/api";

const card = (key: string, column: string, link: string, updated = "2026-11-30T10:00:00Z"): BoardCard => ({
  key, side: "BUYING", column, kind: "deal", entity_id: key, player_id: key, player_name: key, player_position: "MID",
  counterparty: "Chelsea", amount: 1, detail: "", whose_move: "their", deadline: null, link, updated_at: updated, others: 0,
});
const board = (cards: BoardCard[]): Board => ({
  columns: [{ key: "x", label: "X", cards }], closed: [], counts: { buying: 0, selling: 0, your_move: 0 },
});
const waiting = (link: string): DashboardItem => ({
  kind: "deal", id: link, player_name: "W", club_name: "Chelsea", amount: 1, reason: "Your move", link, deadline: null,
});

describe("transfersForCard", () => {
  it("leaves out a card already waiting on you, matching links loosely", () => {
    expect(normaliseLink("/deals/d1/?tab=terms#x")).toBe("/deals/d1");
    const b = board([card("caicedo", "terms", "/deals/d1"), card("odegaard", "terms", "/deals/d2")]);
    const { inProgress, positionOf } = transfersForCard(b, [waiting("/deals/d1/?from=dashboard")]);
    expect(inProgress.map((c) => c.key)).toEqual(["odegaard"]);
    expect(positionOf(waiting("/deals/d1"))).toBe("MID");
    // By the player when the board links to another of his offers.
    expect(positionOf({ ...waiting("/offers/x"), player_id: "odegaard" })).toBe("MID");
    expect(positionOf(waiting("/offers/x"))).toBeNull();
  });

  it("drops completed, and sorts furthest stage first, then most recent", () => {
    const b = board([
      card("listed", "listed", "/sales/1"),
      card("fee", "fee_agreed", "/deals/a", "2026-11-01T00:00:00Z"),
      card("fee2", "fee_agreed", "/deals/b", "2026-11-20T00:00:00Z"),
      card("paper", "paperwork", "/deals/c"),
      card("done", "done", "/deals/d"),
    ]);
    expect(transfersForCard(b, []).inProgress.map((c) => c.key)).toEqual(["paper", "fee2", "fee", "listed"]);
  });

  it("copes with no board yet", () => {
    expect(transfersForCard(undefined, [waiting("/offers/o1")]).inProgress).toEqual([]);
  });
});

describe("groupWaiting", () => {
  const offer = (id: string, club: string | null, amount: number | null, deadline: string | null, over: Partial<DashboardItem> = {}): DashboardItem => ({
    kind: "offer", id, player_id: "rice", player_name: "D. Rice", club_name: club, amount, deadline,
    reason: "New offer to answer", link: `/offers/${id}`, side: "SELLING", ...over,
  });
  const three = [offer("a", "Brentford", 30, "2027-01-03T00:00:00Z"), offer("b", "Tottenham", 33.5, "2027-01-05T00:00:00Z"),
    offer("c", "Fulham", 20, "2027-01-02T00:00:00Z")];

  it("makes offers for one of our players one row: the best offer, and the first deadline", () => {
    const rows = groupWaiting(three);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({
      offers: 3, reason: "3 offers to compare, best from Tottenham", club_name: "3 clubs", amount: 33.5,
      deadline: "2027-01-02T00:00:00Z", link: "/offers/b", player_name: "D. Rice",
    });
  });

  it("names no best club when it's hidden, unknown or level with another", () => {
    const reason = (o: DashboardItem) => groupWaiting([three[0], o])[0].reason;
    expect(reason(offer("b", "A Premier League club", 40, null, { club_hidden: true }))).toBe("2 offers to compare");
    expect(reason(offer("b", null, 40, null))).toBe("2 offers to compare");
    expect(reason(offer("b", "Tottenham", 30, null))).toBe("2 offers to compare");
    // Amounts come from the API as text: compared as numbers.
    expect(reason(offer("b", "Tottenham", "100" as unknown as number, null))).toBe("2 offers to compare, best from Tottenham");
  });

  it("ranks nothing when one is a loan: no best, no amount, the soonest to answer", () => {
    const [row] = groupWaiting([...three, offer("d", "Leeds", 50, null, { is_loan: true })]);
    expect(row).toMatchObject({ reason: "4 offers to compare", amount: null, link: "/offers/c", is_loan: false });
  });

  it("keeps everything else apart", () => {
    const items = [offer("a", "X", 1, null, { side: "BUYING" }), offer("b", "Y", 2, null, { side: "BUYING" }),
      offer("c", "Z", 3, null, { player_id: null }), offer("d", "Z", 3, null, { player_id: null }),
      offer("e", "Z", 3, null, { kind: "deal" }), offer("f", "Z", 3, null, { kind: "enquiry" }), offer("g", "Z", 3, null)];
    expect(groupWaiting(items).map((r) => [r.id, r.offers])).toEqual(["a", "b", "c", "d", "e", "f", "g"].map((id) => [id, 1]));
  });

  it("puts the earliest deadline first, whatever its kind, then the server's order", () => {
    const items = [offer("none1", "X", 1, null, { kind: "approval", player_id: null }), offer("late", "X", 1, "2027-01-02T00:00:00Z"),
      offer("none2", "X", 1, null, { kind: "enquiry" }), offer("soon", "X", 1, "2027-01-01T09:00:00Z", { kind: "deal" })];
    expect(groupWaiting(items).map((r) => r.id)).toEqual(["soon", "late", "none1", "none2"]);
  });
});

it("says what a transfer in progress is waiting for", () => {
  const status = (kind: BoardCard["kind"], detail: string) => progressStatus({ ...card("x", "offers", "/x"), kind, detail });
  expect(status("offer", "Offer sent · waiting on Tottenham")).toBe("Waiting on Tottenham");
  expect(status("deal", "Paperwork · waiting on Leeds")).toBe("Paperwork, waiting on Leeds");
  expect(status("deal", "Personal terms")).toBe("Personal terms");
  expect(status("listing", "Listed · no offers yet")).toBe("Listed, no offers yet");
});
