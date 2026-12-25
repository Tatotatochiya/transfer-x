import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import MyClubPage from "./MyClubPage";

const { get, caps } = vi.hoisted(() => ({ get: vi.fn(), caps: { current: ["CLUB_ADMIN", "MARKET_WRITE"] } }));
vi.mock("../../lib/api", () => ({ default: { get, post: vi.fn(), put: vi.fn(), patch: vi.fn() } }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: (c: string) => caps.current.includes(c) }) }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }) }));
vi.mock("../../context/ConfirmContext", () => ({ useConfirm: () => vi.fn() }));
vi.mock("../../hooks/useMediaQuery", () => ({ useMediaQuery: () => true }));

const players = [
  { id: "p1", name: "Bid On", position: "MID", age: 24, photo_url: null, market_value: 1_000_000, current_club: { id: "c1" }, active_contract: null },
  { id: "p2", name: "Quiet One", position: "MID", age: 26, photo_url: null, market_value: 1_000_000, current_club: { id: "c1" }, active_contract: null },
];
const check = { needs_attention: 2, without_contract: 2, players: players.map((p) => ({ player_id: p.id, issues: ["NO_CONTRACT"] })) };
let squadCheck: unknown = check;

beforeEach(() => {
  caps.current = ["CLUB_ADMIN", "MARKET_WRITE"];
  squadCheck = check;
  localStorage.clear();
  get.mockImplementation((url: string) => {
    const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 100, pages: 1 });
    const data =
      url === "/clubs/me" ? {
        id: "c1", name: "Fulham", league_name: "Premier League", country: "World", crest_url: null, verified: false, my_role: "OWNER", created_at: "2026-01-01T00:00:00Z",
        finance: { transfer_remaining: "10000000", transfer_budget_total: "20000000", wage_remaining_weekly: "100000", wage_budget_total_weekly: "200000" },
      }
      : url === "/clubs/me/squad-check" ? squadCheck
      : url === "/clubs/c1/players" ? page(players)
      : url === "/board" ? { columns: [{ key: "offers", label: "Offers", cards: [{
        key: "k", side: "SELLING", column: "offers", kind: "offer", entity_id: "o1", player_id: "p1", player_name: "Bid On", player_position: "MID",
        counterparty: "Leeds", amount: "6000000", detail: "Offer received", whose_move: "your", deadline: null, link: "/offers/o1", updated_at: null, others: 0,
      }] }] }
      : url.startsWith("/sales") ? page([])
      : url.startsWith("/clubs/me/loans") ? [] : {};
    return Promise.resolve({ data });
  });
});

const solid = () => [...document.querySelectorAll("button, a")].filter((e) => /(^|\s)bg-accent(\s|$)/.test(e.className)).map((e) => e.textContent);

describe("MyClubPage", () => {
  it("leads with the contracts to add, then the squad with players in play first", async () => {
    renderWithProviders(<MyClubPage />);
    expect(await screen.findByRole("heading", { name: "Add contracts for 2 players" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Your move: Leeds bid £6M" })).toHaveAttribute("href", "/offers/o1");
    expect(screen.getByRole("heading", { name: "The rest of the squad" })).toBeInTheDocument();
    // "World" isn't a country.
    expect(screen.getByText("Premier League")).toBeInTheDocument();
    expect(solid()).toEqual(["Add contracts"]);
  });

  it("keeps one solid button while the profile is being edited, and on an empty Listings tab", async () => {
    renderWithProviders(<MyClubPage />);
    await screen.findByRole("heading", { name: "Add contracts for 2 players" });
    fireEvent.click(screen.getByRole("tab", { name: /Listings/ }));
    expect(await screen.findByRole("button", { name: "Create listing" })).toBeInTheDocument();
    expect(solid()).toEqual(["Add contracts"]);
    fireEvent.click(screen.getByRole("button", { name: "Edit profile" }));
    expect(screen.getByText("Member since 2026")).toBeInTheDocument();
    expect(solid()).toEqual(["Save changes"]);
  });

  it("gives a scout the facts, with nothing they can't do", async () => {
    caps.current = [];
    renderWithProviders(<MyClubPage />);
    expect(await screen.findByRole("heading", { name: "2 players have no contract" })).toBeInTheDocument();
    await screen.findByText("Quiet One");
    expect(screen.queryByRole("button", { name: /Edit profile|Sell|value/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Add/ })).not.toBeInTheDocument();
    expect(solid()).toEqual([]);
  });

  it("has no contracts panel once they're all in", async () => {
    squadCheck = { needs_attention: 0, without_contract: 0, players: [] };
    renderWithProviders(<MyClubPage />);
    await screen.findByText("Quiet One");
    expect(screen.queryByRole("heading", { name: /contract/ })).not.toBeInTheDocument();
  });
});
