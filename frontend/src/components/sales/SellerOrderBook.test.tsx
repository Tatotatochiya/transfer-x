import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import SellerOrderBook from "./SellerOrderBook";

const api = vi.hoisted(() => ({ get: vi.fn(), defaults: { baseURL: "" } }));
vi.mock("../../lib/api", () => ({ default: api }));

const inHours = (h: number) => new Date(Date.now() + h * 3_600_000 + 60_000).toISOString();
const entry = (id: string, club: string, fee: number | null, over = {}) => ({
  id, rank: 1, kind: "offer", club: { id: club, name: club, crest_url: null }, fee_amount: fee, asked_amount: null, wage_weekly: null,
  deal_type: "PERMANENT", loan_fee: null, status: "SENT", is_countered: false, is_active: true, last_action_at: "2026-11-14T10:00:00Z",
  expires_at: inHours(96), your_move: true, ...over,
});
let model: unknown;

async function show(entries: unknown[], props = {}) {
  api.get.mockImplementation((url: string) => Promise.resolve({
    data: url.startsWith("/valuation") ? model : { role: "seller", active_count: entries.length, entries, summary: "3 clubs · Reserve: Met" } }));
  renderWithProviders(<SellerOrderBook playerId="p" selectedId="new" {...props} />);
  await screen.findAllByRole("row");
  if (model) await screen.findByRole("columnheader", { name: /Against model/ });
  return screen.getAllByRole("row").slice(1);
}

describe("SellerOrderBook", () => {
  beforeEach(() => { model = { fair_value: "31700000", confidence: "HIGH" }; });

  it("says who, how much, against the model and how long is left, and each other row opens its offer", async () => {
    const rows = await show([
      entry("tot", "Tottenham", 33_500_000),
      entry("che", "Chelsea", 31_000_000, { expires_at: inHours(25) }),
      entry("new", "Newcastle", 28_000_000, { expires_at: inHours(5) }),
    ]);
    expect(rows[0]).toHaveTextContent(/Tottenham.*Best.*£33\.5M.*5\.7% over.*4 days/);
    expect(within(rows[0]).getByRole("link", { name: "Tottenham" })).toHaveAttribute("href", "/offers/tot");
    expect(within(rows[0]).getByText("5.7% over")).toHaveClass("text-success-text");
    expect(within(rows[1]).getByText("1 day")).toHaveClass("text-warning-text");
    expect(within(rows[1]).queryByText("Best")).toBeNull();
    expect(rows[2]).toHaveTextContent(/Newcastle.*This offer.*£28M.*11\.7% under.*5h/);
    expect(rows[2]).toHaveClass("bg-accent-bg");
    expect(within(rows[2]).queryByRole("link")).toBeNull();
    expect(within(rows[2]).getByText("5h")).toHaveClass("text-danger-text");
  });

  it("a loan is in its own words: no best, no comparison", async () => {
    const [bid, loan] = await show([entry("new", "Leeds", 10_000_000), entry("l", "Fulham", null, { deal_type: "LOAN", loan_fee: 40_000_000, wage_weekly: 50_000 })]);
    expect(within(loan).getByText("£40M loan fee")).toBeInTheDocument();
    expect(within(loan).getByText("Loan")).toBeInTheDocument();
    expect(within(loan).queryByText(/over|under/)).toBeNull();
    // One transfer bid beside a loan has nothing to be the best of.
    expect(within(bid).queryByText("Best")).toBeNull();
  });

  it("shows what you asked, and colours no deadline that's theirs to meet", async () => {
    const [row] = await show([entry("a", "Leeds", 10_000_000, { asked_amount: 14_000_000, your_move: false, expires_at: inHours(5) })]);
    expect(within(row).getByText("You asked £14M")).toBeInTheDocument();
    expect(within(row).getByText("5h")).toHaveClass("text-text-secondary");
  });

  it("gives full figures when the short ones would hide a difference; level bids are joint best", async () => {
    const [a, b] = await show([entry("a", "Leeds", 33_260_000), entry("b", "Fulham", 33_260_000), entry("c", "Everton", 33_250_000)]);
    expect(within(a).getByText("£33,260,000")).toBeInTheDocument();
    expect(within(a).getByText("Joint best")).toBeInTheDocument();
    expect(within(b).getByText("Joint best")).toBeInTheDocument();
  });

  it("leaves out the comparison with no model value, and lists closed offers apart", async () => {
    model = null;
    const rows = await show([entry("a", "Leeds", 10_000_000), entry("b", "Fulham", 9_000_000, { is_active: false, status: "WITHDRAWN" })], { withSummary: true, saleId: "s" });
    expect(rows).toHaveLength(1);
    expect(screen.queryByText("Against model")).toBeNull();
    expect(screen.getByText("1 closed offer")).toBeInTheDocument();
    expect(screen.getByText("3 clubs · Reserve: Met")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/sales/s/order-book");
  });
});
