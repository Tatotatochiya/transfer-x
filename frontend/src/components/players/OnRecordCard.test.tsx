import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";

import { renderWithProviders } from "../../test/utils";
import type { PlayerDetail, PlayerLedger } from "../../types/api";
import OnRecordCard from "./OnRecordCard";

const show = (player: Record<string, unknown> = {}, ledger: Record<string, unknown> = {}, over: Partial<React.ComponentProps<typeof OnRecordCard>> = {}) =>
  renderWithProviders(<OnRecordCard player={{ id: "p", name: "D. Rice", ...player } as unknown as PlayerDetail}
    ledger={ledger as unknown as PlayerLedger} isMyPlayer={false} signedIn {...over} />);
const row = (label: string) => screen.getByText(label).closest("div")!;

describe("OnRecordCard", () => {
  it("shows what a club last paid for him, and where that came from", () => {
    show({}, { last_transfer: { fee_gbp: 99_700_000, fee_display: "€ 116.6M", date: "2023-07-15", from: "West Ham", to: "Arsenal", source: "API-Football" } });
    expect(row("Last transfer")).toHaveTextContent("£99.7M");
    expect(row("Last transfer")).toHaveTextContent("West Ham to Arsenal, Jul 2023, API-Football");
  });

  it("keeps a newer TransferEx move on its own line, with no fee (review R-14)", () => {
    show({}, {
      last_move: { date: "2026-12-23", from: "Chelsea", to: "Arsenal" },
      last_transfer: { fee_gbp: 70_500_000, fee_display: "€ 80.4M", date: "2022-08-31", from: "Leicester", to: "Chelsea", source: "API-Football" },
    });
    expect(row("Last TransferEx move")).toHaveTextContent("Dec 2026Chelsea to Arsenal");
    expect(row("Last TransferEx move")).not.toHaveTextContent("£");
    expect(row("Last transfer")).toHaveTextContent("£70.5M");
  });

  it("says in words what isn't known", () => {
    show();
    expect(row("Last transfer")).toHaveTextContent("No fee known");
    expect(row("Last TransferEx move")).toHaveTextContent("None known");
    expect(row("Wage")).toHaveTextContent("Not public");
    expect(row("Release clause")).toHaveTextContent("None known");
    expect(row("Market value")).toHaveTextContent("Not known");
    expect(row("Born")).toHaveTextContent("Not known");
  });

  it("another club's player: the public estimate, never his contract's wage", () => {
    show({ wage_weekly: 240_000, wage_currency: "GBP", wage_source: "CAPOLOGY", active_contract: { wage_weekly: 999_000, release_clause: 80_000_000 } });
    expect(row("Wage")).toHaveTextContent("£240K a week");
    expect(row("Wage")).toHaveTextContent("Capology estimate");
    expect(row("Release clause")).toHaveTextContent("£80M");
  });

  it("your own player: the wage from his contract", () => {
    show({ active_contract: { wage_weekly: 250_000, start_date: "2023-07-01" } }, {}, { isMyPlayer: true });
    expect(row("Wage")).toHaveTextContent("£250K a week");
    expect(row("Wage")).toHaveTextContent("From his contract");
    expect(row("Contract began")).toHaveTextContent("Jul 2023");
  });

  it("signed out, points to signing in for what members see; and what his listing says, when asked", () => {
    show({ birth_date: "1999-01-14", birth_place: "London", birth_country: "England" }, {}, { signedIn: false, sale: "For sale" });
    expect(row("Release clause")).toHaveTextContent("Sign in to see");
    expect(row("Listed")).toHaveTextContent("For sale");
    expect(row("Born")).toHaveTextContent("14 Jan 1999London, England");
  });
});
