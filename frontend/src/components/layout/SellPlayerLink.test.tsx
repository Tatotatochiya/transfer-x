import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import SellPlayerLink from "./SellPlayerLink";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
const auth = vi.hoisted(() => ({ value: { isAuthenticated: true, userType: "CLUB", hasClub: true, viewedBy: null as string | null } }));
vi.mock("../../hooks/useAuth", () => ({ useAuth: () => auth.value }));
const caps = vi.hoisted(() => ({ marketWrite: true }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: () => caps.marketWrite }) }));

const link = () => screen.queryByRole("link", { name: "Sell a player" });

describe("SellPlayerLink", () => {
  beforeEach(() => {
    auth.value = { isAuthenticated: true, userType: "CLUB", hasClub: true, viewedBy: null };
    caps.marketWrite = true;
    api.get.mockReset().mockResolvedValue({ data: { playable: true } });
  });

  it("goes to a new listing", () => {
    renderWithProviders(<SellPlayerLink />);
    expect(link()).toHaveAttribute("href", "/sales/new");
  });

  it("goes away when the club is not playable", async () => {
    api.get.mockResolvedValue({ data: { playable: false } });
    renderWithProviders(<SellPlayerLink />);
    await waitFor(() => expect(link()).not.toBeInTheDocument());
  });

  it("isn't there for a role that can't trade, an agent, or a view-as tab", () => {
    caps.marketWrite = false;
    renderWithProviders(<SellPlayerLink />).unmount();
    expect(link()).not.toBeInTheDocument();
    caps.marketWrite = true;
    auth.value = { ...auth.value, userType: "AGENT" };
    const agent = renderWithProviders(<SellPlayerLink />);
    expect(link()).not.toBeInTheDocument();
    agent.unmount();
    auth.value = { isAuthenticated: true, userType: "CLUB", hasClub: true, viewedBy: "staff@transferx" };
    renderWithProviders(<SellPlayerLink />);
    expect(link()).not.toBeInTheDocument();
  });
});
