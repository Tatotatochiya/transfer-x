import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../../test/utils";
import FactsStrip from "./FactsStrip";
import type { FairValueSignal, PlayerDetail } from "../../../types/api";

const player = (over: Record<string, unknown> = {}) =>
  ({ id: "p", name: "D. Rice", status: "CONTRACTED", contract_expiry: null, active_contract: null, ...over }) as unknown as PlayerDetail;
const model = (over: Partial<FairValueSignal> = {}) =>
  ({ fair_value: 44_000_000, fair_value_low: 30_800_000, fair_value_high: 57_300_000, confidence: "HIGH", free_transfer_likely: false, ...over }) as FairValueSignal;

function show(props: Partial<React.ComponentProps<typeof FactsStrip>> = {}) {
  const onSave = vi.fn();
  renderWithProviders(<FactsStrip player={player()} fairValue={model()} form={{ score: null, trend: null }} isMyPlayer={false}
    valuationPending={false} onSaveValuation={onSave} {...props} />);
  return onSave;
}
const fact = (label: string) => screen.getByText(label).parentElement!;

describe("FactsStrip", () => {
  it("the model's value with its range", () => {
    show();
    expect(fact("Model value")).toHaveTextContent("£44M");
    expect(fact("Model value")).toHaveTextContent("£30.8M low");
    expect(fact("Model value")).toHaveTextContent("£57.3M high");
  });

  it("says a free transfer is likely in place of the range when the model does", () => {
    show({ fairValue: model({ fair_value: 50_000, fair_value_low: 25_000, fair_value_high: 75_000, free_transfer_likely: true }) });
    expect(fact("Model value")).toHaveTextContent("£50K");
    expect(fact("Model value")).toHaveTextContent("Free transfer likely");
    expect(fact("Model value")).not.toHaveTextContent("low");
  });

  it("If you paid that: what's left, or how much you're short", () => {
    show({ finance: { transfer_remaining: 180_500_000 } });
    expect(fact("If you paid that")).toHaveTextContent("£136.5M");
    expect(fact("If you paid that")).toHaveTextContent("left of your £180.5M");
  });

  it("If you paid that, short: in amber words, never a minus figure", () => {
    show({ finance: { transfer_remaining: 40_000_000 } });
    expect(fact("If you paid that")).toHaveTextContent("£4Mmore than you have");
    expect(screen.getByText("£4M")).toHaveClass("text-warning-text");
  });

  it.each([
    ["no budget to take it from", {}],
    ["no model value", { finance: { transfer_remaining: 1 }, fairValue: null }],
    ["a free agent", { finance: { transfer_remaining: 1 }, player: player({ status: "FREE_AGENT" }) }],
    ["your own player", { finance: { transfer_remaining: 1 }, isMyPlayer: true }],
  ] as [string, Partial<React.ComponentProps<typeof FactsStrip>>][])("leaves out If you paid that: %s", (_, props) => {
    show(props);
    expect(screen.queryByText("If you paid that")).toBeNull();
  });

  it("your own player has your value there, edited in place", async () => {
    const onSave = show({ isMyPlayer: true, player: player({ active_contract: { club_valuation: 40_000_000, end_date: "2030-06-30" } }) });
    expect(fact("Your value")).toHaveTextContent("£40M");
    await userEvent.click(screen.getByRole("button", { name: "Edit your value" }));
    const box = screen.getByRole("textbox", { name: "Club valuation in millions of pounds" });
    await userEvent.clear(box);
    await userEvent.type(box, "45{Enter}");
    expect(onSave).toHaveBeenCalledWith(45_000_000);
  });

  it("the contract in words, amber in its last six months", () => {
    const end = new Date(); end.setDate(1); end.setMonth(end.getMonth() + 30);
    show({ player: player({ contract_expiry: end.toISOString() }) });
    expect(fact("Contract")).toHaveTextContent("2 years 6 months left");
  });

  it("form with its trend, and its colour", () => {
    show({ form: { score: 83, trend: -4 } });
    expect(fact("Form, last 5 games")).toHaveTextContent("834 lower than before");
    expect(screen.getByText("83")).toHaveClass("text-success-text");
  });

  it("colours the score it shows, not the one before rounding", () => {
    show({ form: { score: 39.6, trend: null } });
    expect(screen.getByText("40")).toHaveClass("text-text");
  });

  it("says so in words where there's nothing", () => {
    show({ fairValue: null });
    expect(fact("Model value")).toHaveTextContent("Not enough recent data");
    expect(fact("Contract")).toHaveTextContent("Not known");
    expect(fact("Form, last 5 games")).toHaveTextContent("None yet");
  });

  it("signed out, points to signing in; a player account has no model value at all", () => {
    show({ fairValue: null, signedIn: false });
    expect(fact("Model value")).toHaveTextContent("Sign in to see it");
    show({ fairValue: null, showModel: false });
    expect(screen.getAllByText("Model value")).toHaveLength(1);
  });
});
