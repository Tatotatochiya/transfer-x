import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import DealHeader from "./DealHeader";
import type { Deal } from "../../types/api";

const deal = (over: Partial<Deal> = {}) => ({
  id: "d", player_id: "p", deal_type: "LOAN", agreed_fee: 1_500_000, option_to_buy: 9_000_000, obligation_to_buy: true,
  obligation_conditions: null, loan_end: "2027-10-06", seller_club_id: "s", player: { name: "A. Garnacho", position: "FWD" },
  agent: { display_name: "Sofia Reyes" }, buyer_club: { id: "b", name: "Fulham" }, seller_club: { id: "s", name: "Chelsea" }, ...over,
}) as unknown as Deal;
const show = (d: Deal, side: "buyer" | "seller" | null) =>
  renderWithProviders(<DealHeader deal={d} side={side} moreMenu={null} />).container.querySelector("header")!;

describe("DealHeader", () => {
  it("tells the selling club where he's going and what follows", () => {
    const header = show(deal(), "seller");
    expect(header).toHaveTextContent("Loan to Fulham, then they must buyForward, agent Sofia Reyes£1.5Mloan fee");
    expect(screen.getByRole("link", { name: "Fulham" })).toHaveAttribute("href", "/clubs/b");
  });

  it("names the selling club to everyone else", () => {
    expect(show(deal(), "buyer")).toHaveTextContent("Loan to Fulham from Chelsea, then you must buy");
  });

  it.each([
    [{ obligation_conditions: "They stay up" }, "then they must buy if the conditions are met"],
    [{ obligation_to_buy: false }, "then they can buy"],
    [{ option_to_buy: null, obligation_to_buy: false }, "until 6 Oct 2027"],
    [{ deal_type: "PERMANENT" }, "To Fulham from Chelsea, permanent"],
    [{ deal_type: "FREE_TRANSFER", seller_club_id: null }, "To Fulham, free transfer"],
  ] as [Partial<Deal>, string][])("%o reads %s", (over, text) => {
    expect(show(deal(over), null)).toHaveTextContent(text);
  });
});
