import { beforeEach, describe, expect, it, vi } from "vitest";
import { Route, Routes } from "react-router-dom";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import FixturesPanel from "./FixturesPanel";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const fixture = {
  fixture_vendor_id: 1,
  league_id: 39,
  league_name: "Premier League",
  season: 2026,
  round: "Regular Season - 12",
  kickoff_at: "2026-11-28T15:00:00Z",
  venue_name: "Stamford Bridge",
  status_short: "NS",
  status_long: "Not Started",
  home_team_vendor_id: 49,
  home_team_name: "Chelsea",
  home_team_crest_url: null,
  home_goals: null,
  away_team_vendor_id: 529,
  away_team_name: "Barcelona",
  away_team_crest_url: null,
  away_goals: null,
};

function renderPanel() {
  return renderWithProviders(
    <Routes>
      <Route path="/" element={<FixturesPanel vendorTeamId={49} />} />
      <Route path="/clubs/:id" element={<p>Club page</p>} />
      <Route path="/world/teams/:id" element={<p>World team page</p>} />
    </Routes>,
    { initialPath: "/" },
  );
}

describe("FixturesPanel canonical club routing", () => {
  beforeEach(() => {
    api.get.mockReset().mockImplementation((url: string) => {
      if (url === "/fixtures/team/49") return Promise.resolve({ data: [fixture] });
      if (url === "/world/teams/by-vendor/49") return Promise.resolve({ data: { id: "w1", club_id: "c1" } });
      if (url === "/world/teams/by-vendor/529") return Promise.resolve({ data: { id: "w2", club_id: null } });
      return Promise.reject(new Error(`Unexpected GET ${url}`));
    });
  });

  it("navigates to /clubs/{club_id} when a fixture team is playable on TransferEx", async () => {
    renderPanel();
    await userEvent.click(await screen.findByRole("button", { name: "Chelsea" }));
    await waitFor(() => expect(screen.getByText("Club page")).toBeInTheDocument());
  });

  it("navigates to /world/teams/{id} when a fixture team is outside TransferEx", async () => {
    renderPanel();
    await userEvent.click(await screen.findByRole("button", { name: "Barcelona" }));
    await waitFor(() => expect(screen.getByText("World team page")).toBeInTheDocument());
  });
});
