import { describe, expect, it } from "vitest";
import { normaliseLink, transfersForCard } from "./transfers";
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
    const { inProgress, cardFor } = transfersForCard(b, [waiting("/deals/d1/?from=dashboard")]);
    expect(inProgress.map((c) => c.key)).toEqual(["odegaard"]);
    expect(cardFor(waiting("/deals/d1"))?.key).toBe("caicedo");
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
