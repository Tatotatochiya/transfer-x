import { beforeEach, describe, it, expect, vi } from "vitest";
import { fireEvent, screen, within } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import SquadTable from "./SquadTable";
import type { InPlay } from "./inPlay";
import type { Contract, Player } from "../../types/api";

const inMonths = (m: number) => new Date(Date.now() + m * 30 * 86_400_000).toISOString().slice(0, 10);

function contract(endMonths: number, extra: Partial<Contract> = {}): Contract {
  return {
    id: "c", club_id: "club", start_date: null, end_date: inMonths(endMonths),
    wage_weekly: 120_000, release_clause: null, club_valuation: null,
    is_active: true, notes: null, created_at: "2025-01-01T00:00:00Z", ...extra,
  };
}

function player(id: string, name: string, position: Player["position"], active_contract: Contract | null): Player & { active_contract: Contract | null } {
  return {
    id, name, firstname: null, lastname: null, age: 27, nationality: "England", position,
    status: "CONTRACTED", visibility: "PUBLIC", open_to_offers: false, photo_url: null,
    team_name: null, current_club: null, created_at: "2025-01-01T00:00:00Z", updated_at: "2025-01-01T00:00:00Z",
    active_contract,
  } as Player & { active_contract: Contract | null };
}

const SQUAD = [
  player("gk1", "Keeper Long", "GK", contract(30)),
  player("gk2", "Keeper Short", "GK", contract(4)),
  player("d1", "Defender One", "DEF", contract(9, { club_valuation: 18_000_000 })),
  player("f1", "Loanee Striker", "FWD", contract(8)),
];

let wide = true;
vi.mock("../../hooks/useMediaQuery", () => ({ useMediaQuery: () => wide }));
beforeEach(() => { wide = true; localStorage.clear(); });

const names = () => screen.getAllByRole("link").map((a) => a.textContent).filter((n) => SQUAD.some((p) => p.name === n));

describe("SquadTable", () => {
  it("sorts each group by contract months, soonest first", () => {
    renderWithProviders(<SquadTable players={SQUAD} showContractDetails />);
    expect(names()).toEqual(["Keeper Short", "Keeper Long", "Defender One", "Loanee Striker"]);
  });

  it("counts chips and group minimums from the whole squad, not the filter", () => {
    renderWithProviders(<SquadTable players={SQUAD} showContractDetails />);
    fireEvent.click(screen.getByRole("button", { name: /Contract risk 3/ }));
    // Keeper Long is filtered out, but the heading still counts both keepers.
    expect(screen.getByRole("heading", { name: "Goalkeepers 2" })).toBeInTheDocument();
    expect(screen.queryByText("Keeper Long")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Midfielders/ })).not.toBeInTheDocument();
  });

  it("says what a short position needs, and only counts one that isn't short", () => {
    renderWithProviders(<SquadTable players={SQUAD} showContractDetails />);
    expect(screen.getByRole("heading", { name: "Defenders 1 of 4 needed" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Midfielders 0 of 4 needed" })).toBeInTheDocument();
  });

  it("sorts by what's chosen, and remembers it", () => {
    const forms = { gk1: { score: 80, trend: null }, gk2: { score: 40, trend: null } };
    const { unmount } = renderWithProviders(<SquadTable players={SQUAD} showContractDetails formScores={forms} />);
    fireEvent.click(screen.getByRole("button", { name: "Sort: Contract end" }));
    fireEvent.click(screen.getByRole("menuitemradio", { name: /Form/ }));
    expect(names().slice(0, 2)).toEqual(["Keeper Long", "Keeper Short"]);
    unmount();
    renderWithProviders(<SquadTable players={SQUAD} showContractDetails formScores={forms} />);
    expect(screen.getByRole("button", { name: "Sort: Form" })).toBeInTheDocument();
  });

  it("reads a typed '18' as £18M when setting a valuation", () => {
    const onSetValuation = vi.fn();
    renderWithProviders(<SquadTable players={SQUAD} showContractDetails onSetValuation={onSetValuation} />);
    fireEvent.click(screen.getByRole("button", { name: "Set your value of Keeper Short" }));
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "18" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSetValuation).toHaveBeenCalledWith("gk2", 18_000_000);
  });

  it("keeps the old valuation when the text is not a figure", () => {
    const onSetValuation = vi.fn();
    renderWithProviders(<SquadTable players={SQUAD} showContractDetails onSetValuation={onSetValuation} />);
    fireEvent.click(screen.getByRole("button", { name: "Change your value of Defender One, £18M" }));
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "about 20m" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSetValuation).not.toHaveBeenCalled();
  });

  it("still offers Sell while another club is in pre-contract talks he hasn't agreed", () => {
    const talks = (blocks_offers: boolean) => ({
      ...SQUAD[1],
      active_deal: {
        id: "d1", status: "IN_PROGRESS" as const, stage: "PERSONAL_TERMS", buyer_club: { id: "f", name: "Fulham", crest_url: null }, seller_club: null,
        agreed_fee: 0, completed_at: null, blocks_offers,
      },
    });
    const { unmount } = renderWithProviders(<SquadTable players={[talks(false)]} showContractDetails onList={vi.fn()} onUnlist={vi.fn()} />);
    expect(screen.getByText("Fulham in pre-contract talks")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sell Keeper Short" })).toBeInTheDocument();
    unmount();
    renderWithProviders(<SquadTable players={[talks(true)]} showContractDetails onList={vi.fn()} onUnlist={vi.fn()} />);
    expect(screen.queryByRole("button", { name: /^Sell/ })).not.toBeInTheDocument();
    expect(screen.getByText("Transfer to Fulham pending")).toBeInTheDocument();
  });

  it("never offers List or a valuation edit for a loaned-in player", () => {
    const onList = vi.fn();
    renderWithProviders(
      <SquadTable
        players={[SQUAD[3]]}
        showContractDetails
        onList={onList}
        onUnlist={vi.fn()}
        onSetValuation={vi.fn()}
        openListings={new Map()}
        loanedIn={new Map([["f1", { endDate: inMonths(8), parentClubName: "Leeds" }]])}
      />,
    );
    expect(screen.getByText(/^On loan from Leeds until/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Sell/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /your value/ })).not.toBeInTheDocument();
  });

  it("puts players in play first, yours to answer on top, and doesn't repeat them", () => {
    const inPlay = new Map<string, InPlay>([
      ["gk1", { text: "Personal terms with Leeds", link: "/deals/x1", yourMove: false }],
      ["d1", { text: "Leeds bid £6M", link: "/offers/o1", yourMove: true, deadline: new Date(Date.now() + 20.5 * 3_600_000).toISOString() }],
    ]);
    renderWithProviders(
      <SquadTable players={SQUAD} showContractDetails onList={vi.fn()} onUnlist={vi.fn()} openListings={new Map()} inPlay={inPlay} />,
    );
    const card = screen.getByRole("region", { name: "In play 1 needs you" });
    const rows = within(card).getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("Defender OneDEF, 27");
    expect(rows[0]).toHaveTextContent("Your move: Leeds bid £6M20h left");
    expect(within(rows[0]).getByRole("link", { name: /Leeds bid/ })).toHaveAttribute("href", "/offers/o1");
    expect(rows[1]).toHaveTextContent("Personal terms with Leeds");
    expect(screen.getAllByText("Defender One")).toHaveLength(1);
    // Both keepers count, though one is in the card above.
    expect(screen.getByRole("heading", { name: "Goalkeepers 2" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "In play 2" }));
    expect(screen.queryByText("Keeper Short")).not.toBeInTheDocument();
    expect(screen.getByText("Defender One")).toBeInTheDocument();
  });

  it("offers Unlist for a player who's only listed", () => {
    const onUnlist = vi.fn();
    renderWithProviders(
      <SquadTable players={[SQUAD[0]]} showContractDetails onList={vi.fn()} onUnlist={onUnlist} openListings={new Map([["gk1", "s1"]])} />,
    );
    expect(screen.getByRole("link", { name: "Listed" })).toHaveAttribute("href", "/sales/s1");
    fireEvent.click(screen.getByRole("button", { name: "Unlist Keeper Long" }));
    expect(onUnlist).toHaveBeenCalledWith("s1", { id: "gk1", name: "Keeper Long" });
  });

  it("links a missing contract to where it's added, only for someone who may", () => {
    const bare = [player("m1", "No Papers", "MID", null)];
    const { unmount } = renderWithProviders(<SquadTable players={bare} showContractDetails addContractTo="/club/squad-check" />);
    expect(screen.getByRole("link", { name: "Add No Papers's contract" })).toHaveAttribute("href", "/club/squad-check");
    unmount();
    const { container } = renderWithProviders(<SquadTable players={bare} showContractDetails />);
    expect(screen.queryByRole("link", { name: /contract/ })).not.toBeInTheDocument();
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(container).not.toHaveTextContent("—");
  });

  it("keeps wages, valuations, actions and In play off another club's squad", () => {
    const { container } = renderWithProviders(
      <SquadTable players={[{ ...SQUAD[2], active_deal: {
        id: "x", status: "IN_PROGRESS", stage: "PAPERWORK", buyer_club: { id: "f", name: "Fulham", crest_url: null }, seller_club: null,
        agreed_fee: null, completed_at: null,
      } } as never]} />,
    );
    expect(container).not.toHaveTextContent(/120K|£18M|Fulham/);
    expect(screen.getByText("Transfer pending")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: /In play/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Sell|value/ })).not.toBeInTheDocument();
  });

  it("puts a phone row's actions behind More", () => {
    wide = false;
    const onSetValuation = vi.fn();
    renderWithProviders(
      <SquadTable players={[player("m1", "No Papers", "MID", null)]} showContractDetails onList={vi.fn()} onSetValuation={onSetValuation}
        addContractTo="/club/squad-check" formScores={{ m1: { score: 44, trend: null } }} />,
    );
    expect(screen.getByText(/^Form/)).toHaveTextContent("Form 44");
    fireEvent.click(screen.getByRole("button", { name: "More for No Papers" }));
    expect(screen.getAllByRole("menuitem").map((m) => m.textContent)).toEqual(["Sell", "Set your value", "Add contract"]);
    fireEvent.click(screen.getByRole("menuitem", { name: "Set your value" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "2.5m" } });
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Enter" });
    expect(onSetValuation).toHaveBeenCalledWith("m1", 2_500_000);
  });
});
