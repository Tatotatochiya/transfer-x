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
