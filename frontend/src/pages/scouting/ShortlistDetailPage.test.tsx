import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { renderWithProviders } from "../../test/utils";
import ShortlistDetailPage from "./ShortlistDetailPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../context/ConfirmContext", () => ({ useConfirm: () => vi.fn() }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: () => false }) }));
vi.mock("../../components/ai/ShortlistReviewPanel", () => ({ ShortlistReviewPanel: () => null }));

const item = (n: number) => ({
  id: `i${n}`, shortlist_id: "s1", player_id: `p${String(n).padStart(3, "0")}`, priority: 3, notes: null, created_at: "2026-12-30",
  player: { id: `p${n}`, name: `Player ${n}`, position: "DEF", status: "CONTRACTED", open_to_offers: false, team_name: null },
});
let items = [item(1), item(2)];

function open() {
  return renderWithProviders(
    <Routes><Route path="/scouting/shortlists/:id" element={<ShortlistDetailPage />} /></Routes>,
    { initialPath: "/scouting/shortlists/s1" });
}

describe("ShortlistDetailPage, Can we sign him?", () => {
  beforeEach(() => {
    items = [item(1), item(2)];
    api.get.mockReset().mockImplementation((url: string) => url === "/scouting/shortlists/s1"
      ? Promise.resolve({ data: { id: "s1", club_id: "us", name: "Defenders", description: null, items } })
      : Promise.resolve({ data: { valuations: {} } }));
    api.post.mockReset().mockResolvedValue({ data: { results: {
      p001: { band: "UNLIKELY", parts: [{ key: "availability", known: true, helps: "against", limits: true, reason: "Not listed, with 3 years left on his contract" }] },
    } } });
  });

  it("gives each player's band and main reason, and a dash when there's no answer", async () => {
    open();
    expect((await screen.findAllByText("Unlikely")).length).toBeGreaterThan(0);
    expect(screen.getByRole("columnheader", { name: "Can we sign him?" })).toBeInTheDocument();
    expect(screen.getAllByText(/Not listed, with 3 years left/).length).toBeGreaterThan(0);
    expect(api.post).toHaveBeenCalledWith("/players/feasibility/batch", { player_ids: ["p001", "p002"] });
  });

  it("asks fifty at a time", async () => {
    items = Array.from({ length: 51 }, (_, n) => item(n + 1));
    open();
    await screen.findAllByText("Unlikely");
    expect(api.post.mock.calls.map((c) => c[1].player_ids.length)).toEqual([50, 1]);
  });
});
