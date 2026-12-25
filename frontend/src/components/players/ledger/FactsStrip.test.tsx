import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../../test/utils";
import FactsStrip from "./FactsStrip";
import type { FairValueSignal, PlayerDetail } from "../../../types/api";

const player = { id: "p", name: "D. Rice", market_value: null, wage_weekly: null, active_contract: null } as unknown as PlayerDetail;

describe("FactsStrip last transfer", () => {
  it("shows what a club last paid for him beside the model's value", () => {
    renderWithProviders(<FactsStrip player={player} fairValue={null} form={{ score: null, trend: null }} isMyPlayer={false}
      valuationPending={false} onSaveValuation={vi.fn()}
      lastTransfer={{ fee_gbp: 99_700_000, fee_display: "€ 116.6M", date: "2023-07-15", from: "West Ham", to: "Arsenal", source: "API-Football" }} />);
    const cell = screen.getByText("Last transfer").parentElement!;
    expect(cell).toHaveTextContent("West Ham → Arsenal");
    expect(cell).toHaveTextContent("2023");
    expect(cell).toHaveTextContent("API-Football");
  });

  it("shows a newer TransferEx move, and keeps the older fee as the last on record (review R-14)", () => {
    renderWithProviders(<FactsStrip player={player} fairValue={null} form={{ score: null, trend: null }} isMyPlayer={false}
      valuationPending={false} onSaveValuation={vi.fn()}
      lastMove={{ date: "2026-12-23", from: "Chelsea", to: "Arsenal" }}
      lastTransfer={{ fee_gbp: 70_500_000, fee_display: "€ 80.4M", date: "2022-08-31", from: "Leicester", to: "Chelsea", source: "API-Football" }} />);
    const move = screen.getByText("Last transfer").parentElement!;
    expect(move).toHaveTextContent("Dec 2026");
    expect(move).toHaveTextContent("Chelsea → Arsenal");
    expect(move).not.toHaveTextContent("£");
    expect(screen.getByText("Last fee on record").parentElement!).toHaveTextContent("£70.5M");
  });

  it("names a staff-entered source, without its note", () => {
    renderWithProviders(<FactsStrip player={player} fairValue={null} form={{ score: null, trend: null }} isMyPlayer={false}
      valuationPending={false} onSaveValuation={vi.fn()}
      lastTransfer={{ fee_gbp: 105_000_000, fee_display: "£ 105M", date: "2023-07-15", from: "Ajax", to: "Arsenal", source: "Staff-entered" }} />);
    const cell = screen.getByText("Last transfer").parentElement!;
    expect(cell).toHaveTextContent("Staff-entered");
    expect(cell).not.toHaveAttribute("title");
  });

  it("says when there's no fee on record", () => {
    renderWithProviders(<FactsStrip player={player} fairValue={null} form={{ score: null, trend: null }} isMyPlayer={false}
      valuationPending={false} onSaveValuation={vi.fn()} lastTransfer={null} />);
    expect(screen.getByText(/Last transfer: No fee on record/)).toBeInTheDocument();
  });

  it("says a free transfer is likely in place of the range when the model does", () => {
    const fairValue = { fair_value: 50_000, fair_value_low: 25_000, fair_value_high: 75_000, free_transfer_likely: true } as unknown as FairValueSignal;
    renderWithProviders(<FactsStrip player={player} fairValue={fairValue} form={{ score: null, trend: null }} isMyPlayer={false}
      valuationPending={false} onSaveValuation={vi.fn()} lastTransfer={null} />);
    const cell = screen.getByText("Model value").parentElement!;
    expect(cell).toHaveTextContent("£50K");
    expect(cell).toHaveTextContent("Free transfer likely");
    expect(cell).not.toHaveTextContent("Range");
  });

  it("clamps the Bid label inside the card when the offer sits near the low end", () => {
    const fairValue = { fair_value: 47_400_000, fair_value_low: 29_900_000, fair_value_high: 65_000_000, free_transfer_likely: false } as unknown as FairValueSignal;
    renderWithProviders(
      <FactsStrip
        player={player}
        fairValue={fairValue}
        form={{ score: 43, trend: null }}
        isMyPlayer={false}
        valuationPending={false}
        onSaveValuation={vi.fn()}
        myOffer={{ id: "o1", feeAmount: 30_000_000, isLoan: false }}
      />,
    );
    const bidLabel = screen.getByText("Bid £30M");
    expect(bidLabel.className).toContain("text-left");
    expect(bidLabel.className).not.toContain("-translate-x-1/2");
    expect(bidLabel).toHaveStyle({ left: "0px" });
  });
});
