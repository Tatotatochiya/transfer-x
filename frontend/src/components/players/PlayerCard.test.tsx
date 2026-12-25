import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import type { FairValueSignal, NLPlayerSearchResult, Player } from "../../types/api";
import type { PriceViewer } from "../../lib/playerPrice";
import { rowFromPlayer, rowFromSearchResult } from "../../lib/playerRow";
import PlayerCard from "./PlayerCard";
import PlayerListRow from "./PlayerListRow";

const api = vi.hoisted(() => ({ get: vi.fn().mockResolvedValue({ data: [] }), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../store/auth", () => ({ useAuthStore: () => ({ accessToken: "token" }) }));
vi.mock("../../hooks/useClubCapabilities", () => ({
  useClubCapabilities: () => ({ membership: { role: "OWNER" }, can: () => true }),
}));

// Only the fields the card reads; the rest of Player doesn't matter here.
const SALAH = {
  id: "p1", name: "Mohamed Salah", age: 32, nationality: "Egypt", position: "FWD", status: "CONTRACTED",
  open_to_offers: false, photo_url: null, team_name: "Liverpool", current_club: null, world_team: null,
} as unknown as Player;
const listed = { open_to_offers: true, listed_for: "TRANSFER" } as const;

const card = (over: Partial<Player> = {}, o: { form?: number | null; signal?: FairValueSignal | null; viewer?: PriceViewer; layout?: "card" | "row" } = {}) =>
  renderWithProviders(<PlayerCard layout={o.layout} row={rowFromPlayer({ ...SALAH, ...over }, o.signal, o.form, o.viewer ?? "buyer")} />);

describe.each(["card", "row"] as const)("PlayerCard, %s", (layout) => {
  it("his name links to him, with the whole name as its title", () => {
    card({}, { layout });
    const link = screen.getByRole("link", { name: "Mohamed Salah" });
    expect(link).toHaveAttribute("href", "/players/market/p1");
    expect(link).toHaveAttribute("title", "Mohamed Salah");
  });

  it("reads position, then club and age; no Contracted badge and no nationality", () => {
    const { container } = card({}, { layout });
    expect(screen.getByText("FWD")).toBeInTheDocument();
    expect(container).toHaveTextContent("Liverpool, 32");
    expect(container).not.toHaveTextContent(/Contracted|Egypt/);
  });

  it("prefers his TransferEx club's name", () => {
    const { container } = card({ current_club: { id: "c1", name: "Liverpool FC", crest_url: null } }, { layout });
    expect(container).toHaveTextContent("Liverpool FC, 32");
  });

  it("says Free agent in place of the club", () => {
    const { container } = card({ team_name: null, status: "FREE_AGENT" }, { layout });
    expect(container).toHaveTextContent("Free agent, 32");
    expect(screen.getByText("Free")).toBeInTheDocument();
  });

  it("tags him For sale only when he's listed, and For loan on a loan-only listing", () => {
    const { unmount } = card({}, { layout });
    expect(screen.queryByText("For sale")).toBeNull();
    unmount();
    const sale = card(listed, { layout });
    expect(screen.getByText("For sale")).toBeInTheDocument();
    sale.unmount();
    card({ ...listed, listed_for: "LOAN" }, { layout });
    expect(screen.getByText("For loan")).toBeInTheDocument();
    expect(screen.queryByText("For sale")).toBeNull();
  });

  it("shows form when there is one", () => {
    const { unmount } = card({}, { layout, form: 72 });
    expect(screen.getByText("Form 72")).toBeInTheDocument();
    unmount();
    card({}, { layout, form: null });
    expect(screen.queryByText(/^Form/)).toBeNull();
  });

  it("compares and shortlists without leaving the page", async () => {
    card({}, { layout });
    const compare = screen.getByRole("button", { name: "Compare Mohamed Salah" });
    await userEvent.click(compare);
    expect(compare).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: "Shortlist Mohamed Salah" }));
    expect(screen.getByRole("menu")).toBeInTheDocument();
  });
});

describe("PlayerCard prices", () => {
  it("listed without a price asks for an offer, but not when the listing isn't shown to this viewer", () => {
    const { unmount } = card(listed, { signal: null });
    expect(screen.getByText("Make an offer")).toBeInTheDocument();
    expect(screen.getByText("No model value")).toBeInTheDocument();
    unmount();
    // Signed out: he's listed, but the terms aren't sent.
    const { container } = card({ open_to_offers: true, listed_for: null }, { viewer: "other" });
    expect(screen.getByText("For sale")).toBeInTheDocument();
    expect(container).not.toHaveTextContent(/offer|No model value/);
  });

  it("shows an asking price the model has nothing to compare with", () => {
    const { container } = card({ ...listed, asking_price: 16_000_000 }, { signal: null });
    expect(container).toHaveTextContent("£16M asking");
    expect(container).not.toHaveTextContent("Make an offer");
  });
});

describe("PlayerCard photo", () => {
  it("shows initials with no photo, or a broken one", () => {
    const { container, unmount } = card({ photo_url: "https://example.com/salah.jpg" });
    const img = container.querySelector("img")!;
    expect(img).toHaveAttribute("alt", ""); // decorative: the name is beside it
    fireEvent.error(img);
    expect(screen.getByText("MS")).toBeInTheDocument();
    unmount();
    card();
    expect(screen.getByText("MS")).toBeInTheDocument();
  });
});

describe("PlayerListRow", () => {
  it("adds nationality, wage and an outlined Make offer for a club", () => {
    const { container, unmount } = renderWithProviders(<PlayerListRow row={rowFromPlayer(SALAH, null, 72, "buyer")} wage={120_000} />);
    expect(container).toHaveTextContent("Liverpool, 32, Egypt");
    expect(container).toHaveTextContent("£120K a week");
    expect(screen.getByRole("link", { name: "Make offer" })).not.toHaveClass("bg-accent");
    unmount();
    renderWithProviders(<PlayerListRow row={rowFromPlayer(SALAH, null, 72, "other")} canAct={false} />);
    expect(screen.queryByRole("link", { name: "Make offer" })).toBeNull();
  });
});

describe("rowFromSearchResult", () => {
  const r = (over: Partial<NLPlayerSearchResult>) => rowFromSearchResult({
    player_id: "n1", name: "N", age: 21, position: "DEF", nationality: "Spain", current_club: "Valencia",
    form_score: 64, open_to_offers: false, price: 9_000_000, price_basis: "model", ...over,
  }, "buyer");

  it("reads what the one price it carries is", () => {
    expect(r({}).price).toMatchObject({ main: "£9M", unit: "model" });
    expect(r({ open_to_offers: true, price_basis: "listed" })).toMatchObject({ tag: "For sale", price: { main: "£9M", unit: "asking" } });
    expect(r({ open_to_offers: true }).price).toMatchObject({ main: "Make an offer", note: { text: "£9M model" } });
    expect(r({ price: null, price_basis: null }).price).toMatchObject({ main: null, note: { text: "No model value" } });
    expect(r({ price: 0, price_basis: "free agent" }).price.main).toBe("Free");
  });
});
