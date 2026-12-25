import { expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import BuyerOrderBook from "./BuyerOrderBook";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

function show(over: Record<string, unknown>) {
  api.get.mockResolvedValue({ data: {
    sale_id: "s1", role: "buyer", active_count: null, entries: [], summary: "", tiers: [], other_interest: false,
    your_rank: null, is_leading: false, your_entry: null, ...over } });
  return renderWithProviders(<BuyerOrderBook saleId="s1" />);
}

it("with nothing shared, says who decides and gives no count (review R-05)", async () => {
  const { container } = show({});
  expect(await screen.findByText("Nothing to show about other offers. The selling club decides what bidders see.")).toBeInTheDocument();
  expect(container.textContent).not.toMatch(/\d|only offer/);
});

it("says there's other interest, without a number", async () => {
  const { container } = show({ other_interest: true });
  expect(await screen.findByText(/other interest in this player/)).toBeInTheDocument();
  expect(container.textContent).not.toMatch(/\d/);
});

it("shows the place when the seller shares ranking", async () => {
  show({ other_interest: true, active_count: 3, your_rank: 2 });
  expect(await screen.findByText("#2")).toBeInTheDocument();
});

const countered = { fee_amount: 22_000_000, asked_amount: 28_000_000, status: "COUNTERED", is_countered: true, is_active: true, deal_type: "PERMANENT" };

it("after a counter, the buyer's figure is their bid and the seller's is what they ask (review R-11)", async () => {
  show({ your_entry: countered });
  expect(await screen.findByText("£22,000,000")).toBeInTheDocument();
  expect(screen.getByText("They ask £28,000,000")).toBeInTheDocument();
  expect(screen.getByText("Countered")).toBeInTheDocument();
});

it("leaves the buyer's own offer out where the page already shows it", async () => {
  api.get.mockResolvedValue({ data: { sale_id: "s1", role: "buyer", active_count: null, entries: [], summary: "", tiers: [],
    other_interest: true, your_rank: null, is_leading: false, your_entry: countered } });
  renderWithProviders(<BuyerOrderBook saleId="s1" hideOwn />);
  expect(await screen.findByText(/other interest/)).toBeInTheDocument();
  expect(screen.queryByText("£22,000,000")).not.toBeInTheDocument();
});
