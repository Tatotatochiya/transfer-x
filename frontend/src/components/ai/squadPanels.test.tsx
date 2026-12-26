import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithProviders } from "../../test/utils";
import { FilterChips } from "./NLPlayerSearch";
import { MarketRecommendationsPanel } from "./MarketRecommendationsPanel";
import { ScoutReportPanel } from "./ScoutReportPanel";
import { ShortlistReviewPanel } from "./ShortlistReviewPanel";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const position = {
  position: "DEF", players: 14, should_have_at_least: 4, played_recently: 10, average_age: 25, aged_31_or_over: 0,
  contracts_ending_within_12_months: 2, average_form: 38, form_against_the_same_position_at_other_clubs: "worse", status: "COVERED",
};

describe("squad panels", () => {
  beforeEach(() => { api.get.mockReset(); api.post.mockReset(); });

  it("Scout report: the figures, the words, then each position; Update writes it afresh", async () => {
    api.post.mockResolvedValue({ data: {
      summary: "Goalkeeper is the weak spot.", figures: [{ label: "Players", value: 37, kind: "number" }],
      positions: [position], needs: [{ position: "GK", priority: "high", reason: "Form is worse than other clubs." }],
      contracts: [{ player_id: "p1", name: "A. Nallo", position: "DEF", ends: "2027-01-31" }], contracts_total: 3, cached: false,
    } });
    renderWithProviders(<ScoutReportPanel />);
    await userEvent.click(screen.getByRole("button", { name: "Write the report" }));
    expect(await screen.findByText("Goalkeeper is the weak spot.")).toBeInTheDocument();
    expect(screen.getByText("Written by AI")).toBeInTheDocument();
    expect(screen.getByText("Defenders").closest("li")).toHaveTextContent("Enough players14 players10 playing25 average age2 contracts endingform worse than other clubs’");
    expect(screen.getByText("31 Jan 2027")).toBeInTheDocument();
    expect(screen.getByText("and 2 more")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Update the report" }));
    expect(api.post).toHaveBeenLastCalledWith("/ai/squad-analysis", null, { params: { force_refresh: true } });
  });

  it("Scout report: a failure is said plainly, and can be tried again", async () => {
    api.post.mockRejectedValue(new Error("boom"));
    renderWithProviders(<ScoutReportPanel />);
    await userEvent.click(screen.getByRole("button", { name: "Write the report" }));
    expect(await screen.findByRole("button", { name: "Try again" })).toBeEnabled();
  });

  it("Shortlist review: a verdict, the comparison and a note for each player", async () => {
    api.get.mockResolvedValue({ data: {
      summary: "Look at Raya first.", figures: [], missing_positions: ["DEF"], cached: false,
      players: [{ player_id: "p1", name: "D. Raya", position: "GK", age: 30, price: 23_500_000, form: 36, verdict: "UPGRADE",
        comparison: "Liverpool have 5 goalkeepers, 1 in better form.", note: "30, with 1,576 minutes" }],
    } });
    renderWithProviders(<ShortlistReviewPanel shortlistId="s1" itemCount={1} />);
    await userEvent.click(screen.getByRole("button", { name: "Review" }));
    const row = (await screen.findByRole("link", { name: "D. Raya" })).closest("li")!;
    expect(row).toHaveTextContent("GK, 30£23.5MAn upgrade, not a need. Liverpool have 5 goalkeepers, 1 in better form.");
    expect(within(row).getByText("1,576 minutes").tagName).toBe("STRONG");
    expect(screen.getByText("Your squad also needs: defenders")).toBeInTheDocument();
  });

  it("Recommendations: price, form and season beside the reason, and whether he's for sale", async () => {
    const pick = { player_id: "p1", sale_id: null, name: "C. Rushworth", position: "GK", age: 24, club: "Coventry", price: 2_300_000,
      price_basis: "model", for_sale: false, form: 39, appearances: 11, goals: 0, assists: 1, reason: "Only £2.3m." };
    api.get.mockResolvedValue({ data: { total_candidates: 171, budget: 223_700_000, cached: false,
      recommendations: [pick, { ...pick, player_id: "p2", name: "F. Agent", price: 0, club: null, for_sale: true }] } });
    renderWithProviders(<MarketRecommendationsPanel />);
    await userEvent.click(screen.getByRole("button", { name: "Find players" }));
    const row = (await screen.findByRole("link", { name: "C. Rushworth" })).closest("li")!;
    expect(row).toHaveTextContent("GK, 24, Coventry£2.3M39 form11 appearances1 assistEstimate, not listedOnly £2.3M.");
    expect(screen.getByRole("link", { name: "F. Agent" }).closest("li")).toHaveTextContent("Free");
    expect(screen.getByText("£223.7M")).toBeInTheDocument();
  });

  it("Player search says what it couldn't search by", () => {
    const none = { min_age: null, max_age: null, min_form_score: null, nationalities: null, min_height_cm: null, open_to_offers: null };
    renderWithProviders(<FilterChips filters={{ ...none, position: null, positions: ["MID", "FWD"], interpreted_as: "Wingers", not_searched: ["fast"] }} />);
    expect(screen.getByText("MID or FWD")).toBeInTheDocument();
    expect(screen.getByText("TransferEx can’t search by: fast")).toBeInTheDocument();
  });
});
