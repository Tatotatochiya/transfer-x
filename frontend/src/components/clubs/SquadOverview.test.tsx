import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import { MissingContractsPanel, SquadFigures } from "./SquadOverview";
import SquadCharts from "./SquadCharts";
import type { ClubFinance, PlayerDetail } from "../../types/api";

const none = (n: number) => Array.from({ length: n }, (_, i) => ({ player_id: `x${i}`, issues: ["NO_CONTRACT"] }));
const inDays = (d: number) => new Date(Date.now() + d * 86_400_000).toISOString().slice(0, 10);
const player = (id: string, end: string | null, wage: number | null = 50_000) => ({
  id, name: id, position: "MID", age: 24, market_value: 10_000_000, active_contract: end ? { end_date: end, wage_weekly: wage } : null,
}) as unknown as PlayerDetail;
const finance = { transfer_remaining: 180_500_000, transfer_budget_total: 260_000_000, wage_remaining_weekly: 500_000, wage_budget_total_weekly: 900_000 } as ClubFinance;

describe("MissingContractsPanel", () => {
  it("asks someone who can to add them", () => {
    renderWithProviders(<MissingContractsPanel canAdd check={{ without_contract: 24, needs_attention: 25, players: [] }} />);
    expect(screen.getByRole("heading", { name: "Add contracts for 24 players" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add contracts" })).toHaveAttribute("href", "/club/squad-check");
  });

  it("asks to finish contracts missing only a date or wage", () => {
    renderWithProviders(<MissingContractsPanel canAdd check={{ without_contract: 0, needs_attention: 3, players: [] }} />);
    expect(screen.getByRole("heading", { name: "Finish 3 contracts" })).toBeInTheDocument();
  });

  it("tells everyone else who can", () => {
    renderWithProviders(<MissingContractsPanel canAdd={false} check={{ without_contract: 1, needs_attention: 1, players: [] }} />);
    expect(screen.getByRole("heading", { name: "1 player has no contract" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See who" })).toBeInTheDocument();
    expect(screen.getByText(/Your owner, Sporting Director or Finance can add them/)).toBeInTheDocument();
  });

  it("is gone when nothing is missing", () => {
    const { container } = renderWithProviders(<MissingContractsPanel canAdd check={{ without_contract: 0, needs_attention: 0, players: [] }} />);
    expect(container.querySelector("section")).toBeNull();
  });
});

describe("SquadFigures", () => {
  it("never leaves a 0 alone when contracts are missing", () => {
    const { container } = renderWithProviders(
      <SquadFigures players={[player("a", null)]} total={25} loanedIn={new Map()} finance={finance} check={{ without_contract: 24, needs_attention: 24, players: none(24) }} />);
    expect(container).toHaveTextContent("Players25average age 24.0Contracts ending in a year024 not knownTransfer budget left£180.5Mof £260MWage room a week£500K24 wages not known");
  });

  it("doesn't count a borrowed player's loan as a contract ending", () => {
    const { container } = renderWithProviders(
      <SquadFigures players={[player("a", inDays(100)), player("b", inDays(100))]} total={2} loanedIn={new Map([["b", 1]])} finance={finance} />);
    expect(container).toHaveTextContent("Contracts ending in a year1Transfer");
    expect(container).toHaveTextContent("Wage room a week£500Kof £900K");
  });
});

describe("SquadCharts", () => {
  it("says what's missing instead of charting a few", () => {
    renderWithProviders(<SquadCharts players={[player("a", inDays(100)), player("b", null), player("c", null)]} addContractTo="/club/squad-check" />);
    expect(screen.getByRole("region", { name: "Contracts ending" })).toHaveTextContent("Shows once contracts are added. 2 of 3 players have none.Add contracts");
    expect(screen.getByRole("region", { name: "Ages" })).toHaveTextContent("21 to 253");
  });

  it("charts what's known and says how many aren't", () => {
    renderWithProviders(<SquadCharts players={[player("a", inDays(100)), player("b", inDays(500)), player("c", null)]} />);
    const card = screen.getByRole("region", { name: "Contracts ending" });
    expect(card).toHaveTextContent("Under 6 months1, £10M");
    expect(card).toHaveTextContent("1 date not known");
    expect(screen.getByRole("region", { name: "Wages a week" })).toHaveTextContent("Midfielders£100K");
  });
});
