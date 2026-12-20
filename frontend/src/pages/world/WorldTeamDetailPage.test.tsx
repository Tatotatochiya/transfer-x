import { beforeEach, describe, expect, it, vi } from "vitest";
import { Route, Routes } from "react-router-dom";
import { screen, waitFor } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import WorldTeamDetailPage from "./WorldTeamDetailPage";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

function renderAt(path: string) {
  return renderWithProviders(
    <Routes>
      <Route path="/world/teams/:id" element={<WorldTeamDetailPage />} />
      <Route path="/clubs/:id" element={<p>Redirected to club</p>} />
    </Routes>,
    { initialPath: path },
  );
}

describe("WorldTeamDetailPage canonical redirect", () => {
  beforeEach(() => {
    api.get.mockReset();
  });

  it("redirects playable clubs to /clubs/{club_id} without fetching the world-team squad", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/world/teams/w1") {
        return Promise.resolve({
          data: {
            id: "w1", vendor: "api_sports_v3", vendor_id: "49", name: "Chelsea",
            country: "England", league_name: "Premier League", crest_url: null, season: "2026",
            created_at: "2026-08-18T00:00:00Z", club_id: "c1",
          },
        });
      }
      return Promise.resolve({ data: { items: [], total: 0, page: 1, page_size: 50 } });
    });

    renderAt("/world/teams/w1");
    await waitFor(() => expect(screen.getByText("Redirected to club")).toBeInTheDocument());
    expect(screen.queryByText("Not on TransferEx")).toBeNull();
    expect(api.get.mock.calls.some(([url]) => url === "/world/teams/w1/players")).toBe(false);
  });

  it("renders external world teams with 'Not on TransferEx' and loads their squad", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/world/teams/w2") {
        return Promise.resolve({
          data: {
            id: "w2", vendor: "api_sports_v3", vendor_id: "529", name: "Barcelona",
            country: "Spain", league_name: "La Liga", crest_url: null, season: "2026",
            created_at: "2026-08-18T00:00:00Z", club_id: null,
          },
        });
      }
      if (url === "/world/teams/w2/players") {
        return Promise.resolve({ data: { items: [], total: 0, page: 1, page_size: 50 } });
      }
      return Promise.resolve({ data: {} });
    });

    renderAt("/world/teams/w2");
    expect(await screen.findByRole("heading", { level: 1, name: "Barcelona" })).toBeInTheDocument();
    expect(screen.getByText("Not on TransferEx")).toBeInTheDocument();
    await waitFor(() =>
      expect(api.get.mock.calls.some(([url]) => url === "/world/teams/w2/players")).toBe(true),
    );
  });
});
