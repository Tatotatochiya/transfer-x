import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";

import { renderWithProviders } from "../../test/utils";
import type { PlayerBids } from "../../lib/playerBids";
import type { MyOpenOffer, SituationPanel } from "../../lib/playerSituation";
import PlayerStatusPanel from "./PlayerStatusPanel";

const MODEL = { fair_value: 11_900_000, confidence: "HIGH" as const };
const inDays = (n: number) => new Date(Date.now() + (n * 24 + 1) * 3_600_000).toISOString();

const show = (panel: SituationPanel, model: React.ComponentProps<typeof PlayerStatusPanel>["model"] = MODEL) =>
  renderWithProviders(<PlayerStatusPanel panel={panel} model={model} />);
const headline = () => screen.getByRole("heading", { level: 2 }).textContent;
const card = () => screen.getByRole("heading", { level: 2 }).closest("section")!;

const offer = (over: Partial<MyOpenOffer>): MyOpenOffer => ({
  id: "o", amount: "£36M", yours: "£30M", isLoan: false, expiresAt: inDays(2), otherName: "Tottenham", isMyTurn: true, ...over,
});
const bids = (over: Partial<PlayerBids>): PlayerBids => ({
  count: 3, yourMove: 3, deadline: inDays(1), openId: "o1", best: { amount: 12_578_300, club: "Tottenham" }, only: null, ...over,
});

describe("PlayerStatusPanel", () => {
  it("listed: the price, and the gap in amber when it's over", () => {
    show({ kind: "listed", club: "Chelsea", asking: 31_000_000, loanOnly: false });
    expect(headline()).toBe("Chelsea are asking £31M");
    expect(card()).toHaveTextContent("You can buy him");
    expect(card()).toHaveTextContent("For sale");
    expect(screen.getByText("160.5% over his model value of £11.9M")).toHaveClass("text-warning-text");
  });

  it("listed without a price, for loan, or with no model value", () => {
    const { unmount } = show({ kind: "listed", club: "Chelsea", asking: null, loanOnly: false });
    expect(headline()).toBe("Chelsea are open to offers");
    expect(card()).toHaveTextContent("His model value is £11.9M.");
    unmount();
    const loan = show({ kind: "listed", club: null, asking: null, loanOnly: true });
    expect(headline()).toBe("His club is open to loan offers");
    expect(card()).not.toHaveTextContent("buy him");
    loan.unmount();
    show({ kind: "listed", club: "Chelsea", asking: 31_000_000, loanOnly: false }, null);
    expect(card()).not.toHaveTextContent("model");
  });

  it("countered: what they want, what you offered, and how long you have", () => {
    show({ kind: "my-offer", offer: offer({}) });
    expect(headline()).toBe("Tottenham want £36M");
    expect(card()).toHaveTextContent("Your move");
    expect(card()).toHaveTextContent("You offered £30M.");
    expect(card()).toHaveTextContent("2 days left");
  });

  it("your offer with them: whose turn it is, and no countdown of yours", () => {
    const { unmount } = show({ kind: "my-offer", offer: offer({ amount: "£30M", isMyTurn: false }) });
    expect(headline()).toBe("Tottenham are considering your £30M offer");
    expect(card()).toHaveTextContent("Waiting on Tottenham");
    expect(card()).not.toHaveTextContent("left");
    unmount();
    show({ kind: "my-offer", offer: offer({ amount: "No loan fee", isLoan: true, isMyTurn: false }) });
    expect(headline()).toBe("Tottenham are considering your loan offer");
  });

  it("bids: how many, the best, and the gap in green when it's over", () => {
    show({ kind: "bids", canAnswer: true, bids: bids({}) });
    expect(headline()).toBe("3 clubs have bid for him");
    expect(card()).toHaveTextContent("Best is £12.6M from Tottenham, 5.7% over model.");
    expect(screen.getByText("5.7% over model")).toHaveClass("text-success-text");
    expect(card()).toHaveTextContent("First ends in 1 day");
  });

  it("bids with no best to name, and bids that wait on them", () => {
    const { unmount } = show({ kind: "bids", canAnswer: true, bids: bids({ best: null }) });
    expect(card()).not.toHaveTextContent("Best is");
    unmount();
    show({ kind: "bids", canAnswer: true, bids: bids({ yourMove: 0, deadline: null }) });
    expect(card()).toHaveTextContent("Waiting on 3 clubs");
  });

  it("one bid, named or hidden, and a loan", () => {
    const one = (only: NonNullable<PlayerBids["only"]>) => show({ kind: "bids", canAnswer: true, bids: bids({ count: 1, yourMove: 1, best: null, only }) });
    const first = one({ club: "Leeds", loan: false, amount: "£30M", asked: null });
    expect(headline()).toBe("Leeds have bid £30M for him");
    expect(card()).toHaveTextContent("1 day left");
    first.unmount();
    const hidden = one({ club: null, loan: false, amount: "£30M", asked: null });
    expect(headline()).toBe("An undisclosed club has bid £30M for him");
    hidden.unmount();
    one({ club: "Leeds", loan: true, amount: "£2M loan fee", asked: null });
    expect(headline()).toBe("Leeds want him on loan");
  });

  it("someone who can't answer is told it's their club's move", () => {
    show({ kind: "bids", canAnswer: false, bids: bids({}) });
    expect(card()).toHaveTextContent("Your club's move");
  });

  it("talks, from either side", () => {
    const { unmount } = show({ kind: "their-talks", club: "Fulham" });
    expect(headline()).toBe("Fulham are in pre-contract talks with him");
    expect(card()).toHaveTextContent("You can still sell him until he agrees terms.");
    unmount();
    show({ kind: "your-talks" });
    expect(headline()).toBe("You're in talks with him");
    expect(card()).toHaveTextContent("Other clubs can still approach him until he agrees terms.");
  });
});
