import { beforeEach, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import type { PlayerDetail, Sale } from "../../types/api";
import PricingContext from "./PricingContext";

const api = vi.hoisted(() => ({ get: vi.fn(), defaults: { baseURL: "" } }));
vi.mock("../../lib/api", () => ({ default: api }));

const player = {
  id: "p1", name: "Wesley Fofana", age: 26, position: "DEF", photo_url: null, team_name: null, world_team: null,
  current_club: { id: "c1", name: "Chelsea" }, contract_expiry: null, active_contract: { end_date: "2029-06-30" },
} as unknown as PlayerDetail;
const sale = { asking_price: "30000000.00", availability: "TRANSFER", deadline: null } as unknown as Sale;
const fact = async (label: string) => (await screen.findByText(label)).parentElement!;

beforeEach(() => {
  api.get.mockReset().mockImplementation((url: string) => url.startsWith("/valuation/")
    ? Promise.resolve({ data: { fair_value: "36400000", fair_value_low: "27300000", fair_value_high: "45500000" } })
    : Promise.resolve({ data: { last_transfer: { fee_gbp: 70_500_000, date: "2022-08-31", from: "Leicester", to: "Chelsea" } } }));
});

it("puts the asking price, model value, last fee and contract beside the fee (review R-12)", async () => {
  renderWithProviders(<PricingContext player={player} sale={sale} listingLoading={false} />);
  expect(await screen.findByText("£36.4M")).toBeInTheDocument();
  expect(await fact("Asking price")).toHaveTextContent("£30M");
  expect(await fact("Model value")).toHaveTextContent("£27.3M–£45.5M");
  expect(await fact("Last fee")).toHaveTextContent("£70.5MAug 2022, to Chelsea");
  expect(await fact("Contract until")).toHaveTextContent("30 Jun 2029");
  expect(screen.getByRole("link", { name: "Wesley Fofana" })).toHaveAttribute("href", "/players/market/p1");
});

it("says plainly what isn't known", async () => {
  api.get.mockImplementation((url: string) => url.startsWith("/valuation/") ? Promise.reject(new Error("404")) : Promise.resolve({ data: {} }));
  renderWithProviders(<PricingContext player={{ ...player, active_contract: null }} sale={null} listingLoading={false} />);
  expect(await screen.findByText("None yet")).toBeInTheDocument();
  expect(await fact("Asking price")).toHaveTextContent("Not listed");
  expect(await fact("Last fee")).toHaveTextContent("Not on record");
  expect(await fact("Contract until")).toHaveTextContent("Not on record");
});
