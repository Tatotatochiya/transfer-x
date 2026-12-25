import { describe, expect, it } from "vitest";
import type { OrderBook, OrderBookEntry } from "../types/api";
import { summariseBids } from "./playerBids";

const entry = (id: string, club: string | null, over: Partial<OrderBookEntry> = {}): OrderBookEntry => ({
  rank: 1, kind: "offer", id, club: club ? ({ id: club, name: club } as OrderBookEntry["club"]) : null, fee_amount: 30_000_000,
  wage_weekly: null, deal_type: "PERMANENT", loan_fee: null, status: "SENT", is_countered: false, is_active: true,
  last_action_at: "2026-12-20T10:00:00Z", expires_at: "2026-12-28T10:00:00Z", your_move: true, ...over,
});
const book = (...entries: OrderBookEntry[]) => ({ entries }) as unknown as OrderBook;

describe("summariseBids", () => {
  it("nothing open is nothing to say", () => {
    expect(summariseBids(undefined)).toBeNull();
    expect(summariseBids(book(entry("a", "Leeds", { is_active: false })))).toBeNull();
  });

  it("the best bid, its page, and the earliest deadline of those on you", () => {
    expect(summariseBids(book(
      entry("a", "Leeds", { fee_amount: 28_000_000 }),
      entry("b", "Tottenham", { fee_amount: 33_500_000, expires_at: "2026-12-30T10:00:00Z" }),
      entry("c", "Fulham", { your_move: false, expires_at: "2026-12-26T10:00:00Z" }),
    ))).toEqual({
      count: 3, yourMove: 2, deadline: "2026-12-28T10:00:00Z", openId: "b",
      best: { amount: 33_500_000, club: "Tottenham" }, only: null,
    });
  });

  it("names no club for a hidden buyer, or two level bids", () => {
    expect(summariseBids(book(entry("a", null), entry("b", "Leeds", { fee_amount: 1 })))?.best).toEqual({ amount: 30_000_000, club: null });
    expect(summariseBids(book(entry("a", "Fulham"), entry("b", "Leeds")))?.best).toEqual({ amount: 30_000_000, club: null });
  });

  it("never ranks a loan against a transfer fee", () => {
    const loan = entry("l", "Leeds", { deal_type: "LOAN", fee_amount: null, loan_fee: 2_000_000 });
    expect(summariseBids(book(entry("a", "Fulham"), loan))?.best).toBeNull();
    expect(summariseBids(book(loan))?.only).toEqual({ club: "Leeds", loan: true, amount: "£2M loan fee", asked: null });
  });

  it("one bid you've answered: what you asked for", () => {
    const s = summariseBids(book(entry("a", "Leeds", { is_countered: true, your_move: false, asked_amount: 36_000_000 })));
    expect(s).toMatchObject({ yourMove: 0, deadline: null, only: { amount: "£30M", asked: "£36M" } });
  });
});
