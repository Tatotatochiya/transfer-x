import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import MarketActions from "./MarketActions";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
const auth = vi.hoisted(() => ({ value: { isAuthenticated: true, userType: "CLUB", hasClub: true, viewedBy: null as string | null } }));
vi.mock("../../hooks/useAuth", () => ({ useAuth: () => auth.value }));
const caps = vi.hoisted(() => ({ marketWrite: true }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: () => caps.marketWrite }) }));

describe("MarketActions", () => {
  beforeEach(() => {
    auth.value = { isAuthenticated: true, userType: "CLUB", hasClub: true, viewedBy: null };
    caps.marketWrite = true;
    api.get.mockReset().mockResolvedValue({ data: { playable: true } });
  });

  it("offers Buy a player and Sell a player on desktop using directional tints (not solid bg-accent)", () => {
    renderWithProviders(<MarketActions />);
    const buy = screen.getByRole("link", { name: "Buy a player" });
    const sell = screen.getByRole("link", { name: "Sell a player" });
    expect(buy).toHaveAttribute("href", "/players/market");
    expect(sell).toHaveAttribute("href", "/sales/new");
    expect(buy).toHaveTextContent("Buy a player");
    expect(sell).toHaveTextContent("Sell a player");
    expect(buy.className).toContain("bg-dir-buy-bg");
    expect(sell.className).toContain("bg-dir-sell-bg");
    for (const l of [buy, sell]) expect(l.className).not.toMatch(/\bbg-accent\b/);
  });

  it("uses short Buy and Sell labels in compact mode", () => {
    renderWithProviders(<MarketActions compact />);
    const buy = screen.getByRole("link", { name: "Buy a player" });
    const sell = screen.getByRole("link", { name: "Sell a player" });
    expect(buy).toHaveTextContent("Buy");
    expect(sell).toHaveTextContent("Sell");
    expect(buy).toHaveAttribute("href", "/players/market");
    expect(sell).toHaveAttribute("href", "/sales/new");
    for (const l of [buy, sell]) expect(l.className).not.toMatch(/\bbg-accent\b/);
  });

  it("hides Sell a player when the club is not playable", async () => {
    api.get.mockResolvedValue({ data: { playable: false } });
    renderWithProviders(<MarketActions compact />);
    expect(screen.getByRole("link", { name: "Buy a player" })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "Sell a player" })).not.toBeInTheDocument();
    });
  });

  it("isn't there for a role that can't trade, an agent, or a view-as tab", () => {
    caps.marketWrite = false;
    const { unmount } = renderWithProviders(<MarketActions />);
    expect(screen.queryByRole("link", { name: /Buy a player/ })).not.toBeInTheDocument();
    unmount();
    caps.marketWrite = true;
    auth.value = { ...auth.value, userType: "AGENT" };
    const second = renderWithProviders(<MarketActions />);
    expect(screen.queryByRole("link", { name: /Buy a player/ })).not.toBeInTheDocument();
    second.unmount();
    auth.value = { isAuthenticated: true, userType: "CLUB", hasClub: true, viewedBy: "staff@transferx" };
    renderWithProviders(<MarketActions />);
    expect(screen.queryByRole("link", { name: /Sell/ })).not.toBeInTheDocument();
  });
});
