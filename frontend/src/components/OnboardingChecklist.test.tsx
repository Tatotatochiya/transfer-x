import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithProviders } from "../test/utils";
import { useOnboardingSteps } from "./OnboardingChecklist";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../lib/api", () => ({ default: api }));
const auth = vi.hoisted(() => ({ user: { id: "u1", full_name: null as string | null }, role: "OWNER" }));
vi.mock("../hooks/useAuth", () => ({ useAuth: () => ({ user: auth.user, isClub: true, isSuperuser: false }) }));
vi.mock("../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ role: auth.role }) }));

let club: Record<string, unknown>;

function Steps() {
  const ob = useOnboardingSteps();
  return <ul>{ob?.steps.map((s) => <li key={s.id} data-to={s.to}>{`${s.short} | ${s.label} | ${s.done ? "done" : "todo"}`}</li>)}</ul>;
}

describe("useOnboardingSteps", () => {
  beforeEach(() => {
    try { localStorage.clear(); } catch { /* none */ }
    auth.user = { id: "u1", full_name: null };
    auth.role = "OWNER";
    club = { id: "c1", crest_url: "https://crest", country: "England", brand_primary: null, verified: false,
      finance: { transfer_budget_total: 1, wage_budget_total_weekly: 1 } };
    api.get.mockReset().mockImplementation((url: string) => Promise.resolve({ data: {
      "/clubs/me": club, "/clubs/me/staff": { staff: [], invitations: [] }, "/verification/requests/mine": [],
      "/sales": { items: [], total: 0 }, "/offers/sent": { items: [], total: 0 },
      "/clubs/me/squad-check": { total: 0, needs_attention: 0, confirmed: 0 }, "/scouting/shortlists": [],
    }[url] ?? null }));
  });

  it("asks for your name, and names the profile step crest, country and colours", async () => {
    renderWithProviders(<Steps />);
    const name = await screen.findByText(/^Your name \| Add your name/);
    expect(name).toHaveTextContent("todo");
    expect(name).toHaveAttribute("data-to", "/account#name");
    // Crest and country are in, colours aren't: still done, and it goes to the colours.
    const profile = screen.getByText(/^Crest and colours \| Complete your club profile: crest, country and colours/);
    expect(profile).toHaveTextContent("done");
    expect(profile).toHaveAttribute("data-to", "/club#club-colours");
    expect(screen.getAllByRole("listitem")).toHaveLength(7);
  });

  it("marks the name step done once you have one, for staff too", async () => {
    auth.user = { id: "u1", full_name: "Sam Example" };
    auth.role = "MANAGER";
    renderWithProviders(<Steps />);
    await waitFor(() => expect(screen.getByText(/^Your name/)).toHaveTextContent("done"));
    expect(screen.getAllByRole("listitem")).toHaveLength(3);
  });
});
