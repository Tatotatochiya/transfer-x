import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import AdminBringInPage from "./AdminBringInPage";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

describe("AdminBringInPage", () => {
  it("lists each outside club with the clubs asking and the players", async () => {
    api.get.mockResolvedValue({ data: [{
      world_team_id: "t1", name: "Wigan Athletic", crest_url: null, league: "League One", country: "England",
      on_transferx: false, clubs: ["Alpha FC", "Bravo FC"], players: ["Striker Two", "Winger One"], requests: 3,
      first_requested_at: "2026-11-20T10:00:00Z", last_requested_at: "2026-11-29T10:00:00Z",
    }] });
    renderWithProviders(<AdminBringInPage />);
    expect(await screen.findByText("Wigan Athletic")).toBeInTheDocument();
    expect(screen.getByText("2 clubs")).toBeInTheDocument();
    expect(screen.getByText("Alpha FC, Bravo FC")).toBeInTheDocument();
    expect(screen.getByText("3 requests")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/admin/bring-in-requests");
  });

  it("says when there are none", async () => {
    api.get.mockResolvedValue({ data: [] });
    renderWithProviders(<AdminBringInPage />);
    expect(await screen.findByText("No requests yet")).toBeInTheDocument();
  });
});
