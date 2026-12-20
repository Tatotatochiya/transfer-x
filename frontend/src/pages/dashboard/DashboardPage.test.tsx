import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithProviders } from "../../test/utils";
import DashboardPage from "./DashboardPage";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const caps = vi.hoisted(() => ({ list: ["CLUB_ADMIN", "MARKET_WRITE", "APPROVE_ACTIONS"] as string[] }));
vi.mock("../../hooks/useClubCapabilities", () => ({
  useClubCapabilities: () => ({ membership: null, role: "OWNER", isLoading: false, can: (c: string) => caps.list.includes(c) }),
}));
vi.mock("../../hooks/useAuth", () => ({
  useAuth: () => ({ user: { id: "u1", first_name: "Sam" }, isAuthenticated: true, isClub: true, hasClub: true }),
}));
vi.mock("../../components/ai/Assistant", () => ({ BriefingCard: () => null }));
vi.mock("../../components/ai/ScoutReportPanel", () => ({ ScoutReportPanel: () => null }));
vi.mock("../../components/transfers/TransferWindowBanner", () => ({ default: () => null }));
vi.mock("../../components/deadline/DeadlineBanner", () => ({ default: () => null }));
vi.mock("../../components/OnboardingChecklist", () => ({
  useOnboardingSteps: () => ({ userId: "u1", title: "Get your club set up", done: 3, dismiss: vi.fn(), steps: [
    { id: "p", label: "Profile", short: "Crest and colours", done: false, to: "/club" },
    { id: "s", label: "Squad", short: "Your squad", done: true, to: "/club" },
    { id: "b", label: "Budgets", short: "Budgets", done: true, to: "/club/finance" },
    { id: "t", label: "Team", short: "Your team", done: true, to: "/club/team" },
    { id: "v", label: "Verify", short: "Verification", done: false, to: "/club" },
    { id: "n", label: "Name", short: "Your name", done: false, to: "/account#name" },
  ] }),
  ClubChecklist: () => <p>The full checklist</p>,
}));

const finance = {
  transfer_budget_total: 260_000_000, wage_budget_total_weekly: 50_000_000 / 52, transfer_reserved: 10_000_000,
  wage_reserved_weekly: 0, transfer_committed: 17_500_000, transfer_spent: 0, wage_committed_weekly: 0,
  transfer_remaining: 232_500_000, wage_remaining_weekly: 900_000, approval_threshold: null, updated_at: "",
};
const club = (over: object = {}) => ({
  id: "c1", name: "Arsenal", country: "England", city: "London", league_name: "Premier League",
  crest_url: null, role: "BOTH", verified: true, created_at: "", finance, my_role: "OWNER",
  brand_primary: "#DB0007", brand_secondary: "#FFFFFF", ...over,
});
const players = [
  ...Array.from({ length: 2 }, (_, i) => ({ id: `gk${i}`, position: "GK", age: 25 })),
  ...Array.from({ length: 4 }, (_, i) => ({ id: `d${i}`, position: "DEF", age: 20 })),
  ...Array.from({ length: 4 }, (_, i) => ({ id: `m${i}`, position: "MID", age: 28 })),
  ...Array.from({ length: 2 }, (_, i) => ({ id: `f${i}`, position: "FWD", age: 31 })),
];
const card = (name: string, column: string, whose_move = "their", side = "BUYING") => ({
  key: `${side}:${name}`, side, column, kind: "deal", entity_id: name, player_id: name, player_name: name,
  player_position: "MID", counterparty: "Chelsea", amount: 13_200_000, detail: "", whose_move,
  deadline: null, link: `/deals/${name}`, updated_at: null, others: 0,
});
const board = {
  columns: [
    { key: "talking", label: "Listed", cards: [card("R. Calafiori", "talking", "neither", "SELLING")] },
    { key: "offers", label: "Offers", cards: [card("A. Offer", "offers")] },
    { key: "fee_agreed", label: "Fee agreed", cards: [card("R. Gravenberch", "fee_agreed")] },
    { key: "terms", label: "Personal terms", cards: [card("M. Caicedo", "terms", "your")] },
    { key: "paperwork", label: "Paperwork", cards: [] },
    { key: "done", label: "Completed", cards: [card("B. Saka", "done", "neither", "SELLING")] },
  ],
  closed: [], counts: { buying: 3, selling: 2, your_move: 1 },
};
const waiting = [
  { kind: "deal", id: "d1", player_name: "M. Caicedo", club_name: "Chelsea", amount: 13_200_000,
    reason: "Agent commission to answer", link: "/deals/M. Caicedo", deadline: null },
];

function serve(clubData = club()) {
  api.get.mockReset().mockImplementation((url: string) => {
    const data: Record<string, unknown> = {
      "/clubs/me": clubData,
      "/transfers/window/status": { enforced: false, is_open: false, country: null, current_window: null, next_window: null },
      "/board": board,
      "/deals": { items: [], total: 0 },
      "/clubs/c1/players": { items: players, total: players.length },
      "/scouting/market-hits": [],
      "/clubs/me/expiring-contracts": [{ player_id: "p9", player_name: "J. Jorginho", position: "MID", end_date: "", days_remaining: 45 }],
      "/clubs/me/approvals": [],
      "/clubs/me/dashboard": { waiting_on_you: waiting },
      "/sales": { items: [], total: 0 },
    };
    return Promise.resolve({ data: data[url] ?? null });
  });
}

beforeEach(() => {
  caps.list = ["CLUB_ADMIN", "MARKET_WRITE", "APPROVE_ACTIONS"];
  serve();
});

describe("DashboardPage", () => {
  it("opens with the club's band: its name is the h1, in its colours", async () => {
    renderWithProviders(<DashboardPage />);
    // The file's first render also loads its modules: allow more than the default second.
    expect(await screen.findByRole("heading", { level: 1, name: "Arsenal" }, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Dashboard" })).toBeNull();
    const band = screen.getByTestId("club-band");
    expect(band).toHaveStyle({ backgroundColor: "#DB0007", color: "#FFFFFF" });
    // A slim header: no waiting pill, no greeting (simplified.md §4.1).
    expect(within(band).queryByText(/waiting on you/)).toBeNull();
    expect(within(band).queryByText(/^Good (morning|afternoon|evening)/)).toBeNull();
  }, 10_000); // its wait is 5s: the test's own limit must be longer, or a loaded run times it out first

  it("uses ink on a light primary", async () => {
    serve(club({ brand_primary: "#F5C400", brand_secondary: "#14171F" }));
    renderWithProviders(<DashboardPage />);
    expect(await screen.findByTestId("club-band")).toHaveStyle({ color: "#14171F" });
  });

  it("with no colours there's no box, and no Add club colours (that's a setup step now)", async () => {
    serve(club({ brand_primary: null, brand_secondary: null }));
    renderWithProviders(<DashboardPage />);
    const band = await screen.findByTestId("club-band");
    expect(band.getAttribute("style")).toBeNull();
    expect(band.className).not.toMatch(/rounded-2xl|ring-1|bg-surface/);
    expect(within(band).queryByText("Add club colours")).toBeNull();
  });

  it("Your transfers: waiting on you is the server's list, one button each, and each transfer once", async () => {
    renderWithProviders(<DashboardPage />);
    const card = (await screen.findByRole("heading", { name: "Your transfers" })).closest("section")!;
    expect(within(card).getByRole("link", { name: "All transfers →" })).toHaveAttribute("href", "/board");
    const waitingGroup = (await within(card).findByRole("heading", { name: /Waiting on you/ })).closest("section")!;
    expect(waitingGroup).toHaveTextContent(`Waiting on you ${waiting.length}`);
    const [row] = within(waitingGroup).getAllByRole("listitem");
    // One target, the button, with today's verb for a deal.
    const links = within(row).getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAccessibleName("Open: M. Caicedo, Agent commission to answer");
    expect(links[0]).toHaveAttribute("href", "/deals/M. Caicedo");
    expect(within(row).getByText("BUY")).toBeInTheDocument();
    expect(within(row).getByText(/Chelsea/)).toBeInTheDocument();
    // Caicedo isn't repeated under In progress; completed deals don't show.
    const progress = (await within(card).findByRole("heading", { name: /In progress/ })).closest("section")!;
    expect(within(progress).queryByText("M. Caicedo")).toBeNull();
    expect(within(progress).queryByText("B. Saka")).toBeNull();
    expect(within(progress).queryByText(/nothing for you yet/)).toBeNull();
  });

  it("In progress: furthest stage first, at most three on a phone", async () => {
    renderWithProviders(<DashboardPage />);
    const progress = (await screen.findByRole("heading", { name: /In progress/ })).closest("section")!;
    const rows = within(progress).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    ["R. Gravenberch", "A. Offer", "R. Calafiori"].forEach((name, i) => expect(within(rows[i]).getByText(name)).toBeInTheDocument());
    expect(within(progress).queryByRole("link", { name: /more on Transfers/ })).toBeNull();
  });

  it("collapses more than five waiting rows behind Show all", async () => {
    const many = Array.from({ length: 7 }, (_, i) => ({ ...waiting[0], id: `d${i}`, link: `/deals/x${i}` }));
    api.get.mockImplementation((url: string) => Promise.resolve({ data: url === "/clubs/me/dashboard" ? { waiting_on_you: many }
      : url === "/clubs/me" ? club() : url === "/board" ? board : null }));
    renderWithProviders(<DashboardPage />);
    const group = (await screen.findByRole("heading", { name: /Waiting on you/ })).closest("section")!;
    expect(within(group).getAllByRole("listitem")).toHaveLength(5);
    await userEvent.setup().click(within(group).getByRole("button", { name: "Show all 7" }));
    expect(within(group).getAllByRole("listitem")).toHaveLength(7);
  });

  it("says nothing needs you, with the hint on In progress, when nothing waits", async () => {
    api.get.mockImplementation((url: string) => Promise.resolve({ data: url === "/clubs/me/dashboard" ? { waiting_on_you: [] }
      : url === "/clubs/me" ? club() : url === "/board" ? board : null }));
    renderWithProviders(<DashboardPage />);
    expect(await screen.findByText("Nothing needs you right now.")).toBeInTheDocument();
    expect(screen.getByText(/nothing for you yet/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Waiting on you/ })).toBeNull();
  });

  it("At a glance: four figures, each a link, with problems inside them", async () => {
    renderWithProviders(<DashboardPage />);
    const glance = (await screen.findByRole("heading", { name: "At a glance" })).closest("section")!;
    await within(glance).findByText("Need 1 FWD"); // once the squad and contracts have loaded
    await within(glance).findByText("J. Jorginho in 45 days");
    const links = within(glance).getAllByRole("link");
    expect(links.map((l) => l.getAttribute("href"))).toEqual(["/club/finance", "/club/finance", "/club", "/club"]);
    expect(links[0]).toHaveTextContent("Budget free£232.5Mof £260M"); // phone: the short label
    // Two forwards against a minimum of three.
    expect(within(links[2]).getByText("Need 1 FWD")).toHaveClass("text-danger-text");
    // Jorginho's contract ends in 45 days and he isn't listed.
    expect(within(links[3]).getByText("J. Jorginho in 45 days")).toBeInTheDocument();
    expect(within(links[3]).getByText("1")).toHaveClass("text-warning-text");
  });

  it("warns on a nearly spent budget inside its figure", async () => {
    serve(club({ finance: { ...finance, transfer_remaining: 20_000_000 } }));
    renderWithProviders(<DashboardPage />);
    const glance = (await screen.findByRole("heading", { name: "At a glance" })).closest("section")!;
    const budget = within(glance).getAllByRole("link")[0];
    expect(within(budget).getByText("Only 8% left")).toBeInTheDocument();
    expect(within(budget).getByText("£20M")).toHaveClass("text-warning-text");
  });

  it("In progress shows +N more on Transfers past its limit", async () => {
    const more = { ...board, columns: board.columns.map((c) => c.key === "offers"
      ? { ...c, cards: ["B", "C", "D"].map((n) => card(`${n}. Extra`, "offers")) } : c) };
    api.get.mockImplementation((url: string) => Promise.resolve({ data: url === "/clubs/me/dashboard" ? { waiting_on_you: waiting }
      : url === "/clubs/me" ? club() : url === "/board" ? more : null }));
    renderWithProviders(<DashboardPage />);
    const progress = (await screen.findByRole("heading", { name: /In progress/ })).closest("section")!;
    expect(within(progress).getAllByRole("listitem")).toHaveLength(3);
    expect(within(progress).getByRole("link", { name: "+2 more on Transfers →" })).toHaveAttribute("href", "/board");
  });

  it("hides For you with no shortlist hits and no AI", async () => {
    renderWithProviders(<DashboardPage />);
    await screen.findByRole("heading", { name: "At a glance" });
    expect(screen.queryByRole("heading", { name: "For you" })).toBeNull();
  });

  it("ends with the setup line, which opens the checklist", async () => {
    renderWithProviders(<DashboardPage />);
    const line = await screen.findByRole("button", { name: /Finish setting up your club/ });
    expect(line).toHaveTextContent("3/6");
    expect(line).toHaveTextContent("Crest and colours, verification, your name");
    await userEvent.setup().click(line);
    expect(screen.getByText("The full checklist")).toBeInTheDocument();
  });

  it("has only the three blocks: none of the old cards", async () => {
    renderWithProviders(<DashboardPage />);
    await screen.findByRole("heading", { name: "At a glance" });
    for (const gone of ["Recently completed", "Money", "Your squad", "Needs you", "Transfers in progress", "For you in the market"]) {
      expect(screen.queryByRole("heading", { name: gone })).toBeNull();
    }
    expect(screen.queryByText("Also")).toBeNull();
    expect(screen.queryByText(/Add your name so your team/)).toBeNull();
  });

  it("keeps the club's colour inside the band", async () => {
    const { container } = renderWithProviders(<DashboardPage />);
    const band = await screen.findByTestId("club-band");
    const outside = Array.from(container.querySelectorAll<HTMLElement>("[style]")).filter((el) => !band.contains(el));
    for (const el of outside) {
      expect(el.getAttribute("style") ?? "").not.toMatch(/219,\s*0,\s*7|#DB0007/i);
    }
  });
});
