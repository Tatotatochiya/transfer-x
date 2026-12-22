import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import AdminRealWorldMovesPage from "./AdminRealWorldMovesPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
const askReason = vi.hoisted(() => vi.fn());
vi.mock("../../context/ConfirmContext", () => ({ useAskReason: () => askReason, useConfirm: () => vi.fn() }));
const addToast = vi.hoisted(() => vi.fn());
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ addToast }) }));

const payload = {
  season: "2026",
  checked: 34,
  counts: {
    transfer: 1,
    loan: 1,
    loan_return: 0,
    playing: 1,
    squad: 0,
    to_transferx_club: 2,
    in_deal: 0,
    behind_transferx: 0,
    arrivals: 2,
    departures: 1,
  },
  mismatches: [
    {
      player_id: "dep-1",
      name: "Leaving Luke",
      photo_url: null,
      position: "MID",
      kind: "transfer",
      registered_club_id: "c-chelsea",
      registered_club: "Chelsea",
      real_team_vendor_id: "2932",
      real_club: "Al-Hilal",
      real_club_logo: null,
      real_club_on_transferx_id: null,
      moved_on: "2026-09-01",
      fee: null,
      last_played: null,
      season: "2026",
      case: "moved",
      transferx_move: null,
      open_deal: null,
      apply_blocked: null,
    },
    {
      player_id: "arr-1",
      name: "E. Emegha",
      photo_url: null,
      position: "FWD",
      kind: "playing",
      registered_club_id: null,
      registered_club: null,
      real_team_vendor_id: "49",
      real_club: "Chelsea",
      real_club_logo: null,
      real_club_on_transferx_id: "c-chelsea",
      moved_on: null,
      fee: null,
      last_played: "2026-10-05",
      season: "2026",
      case: "arrival",
      transferx_move: null,
      open_deal: null,
      apply_blocked: null,
    },
    {
      player_id: "arr-loan",
      name: "Loaned Leo",
      photo_url: null,
      position: "DEF",
      kind: "loan",
      registered_club_id: null,
      registered_club: null,
      real_team_vendor_id: "49",
      real_club: "Chelsea",
      real_club_logo: null,
      real_club_on_transferx_id: "c-chelsea",
      moved_on: "2026-08-20",
      fee: null,
      last_played: null,
      season: "2026",
      case: "arrival",
      transferx_move: null,
      open_deal: null,
      apply_blocked: "He is on loan from a club outside TransferEx.",
    },
  ],
};

describe("AdminRealWorldMovesPage arrivals", () => {
  beforeEach(() => {
    api.get.mockReset().mockResolvedValue({ data: payload });
    api.post.mockReset().mockResolvedValue({ data: { applied: [{ player_id: "arr-1", name: "E. Emegha" }], skipped: [] } });
    askReason.mockReset().mockResolvedValue("Confirmed summer arrival");
    addToast.mockReset();
  });

  it("renders departures and arrivals, filters by direction and club, and blocks incoming loans", async () => {
    renderWithProviders(<AdminRealWorldMovesPage />);
    expect(await screen.findByText("E. Emegha")).toBeInTheDocument();
    expect(screen.getAllByText("External").length).toBe(2);

    // Direction filter: Arrivals hides departure.
    await userEvent.click(screen.getByRole("button", { name: "Arrivals (2)" }));
    expect(screen.queryByText("Leaving Luke")).toBeNull();
    expect(screen.getByText("E. Emegha")).toBeInTheDocument();
    expect(screen.getByText("Loaned Leo")).toBeInTheDocument();

    // Incoming loan row can be selected for Record loan, has no permanent Apply button, and shows apply_blocked.
    const loanRow = screen.getByText("Loaned Leo").closest("tr")!;
    expect(within(loanRow).getByRole("checkbox")).toBeEnabled();
    expect(within(loanRow).queryByRole("button", { name: "Apply" })).toBeNull();
    expect(within(loanRow).getByRole("button", { name: "Record loan" })).toBeInTheDocument();
    expect(within(loanRow).getByText("He is on loan from a club outside TransferEx.")).toBeInTheDocument();

    // Club filter matches both departing and arriving Chelsea rows when back on All.
    await userEvent.click(within(screen.getByRole("group", { name: "Move direction" })).getByRole("button", { name: "All (3)" }));
    await userEvent.selectOptions(screen.getByLabelText("TransferEx club"), "Chelsea");
    expect(screen.getByText("Leaving Luke")).toBeInTheDocument();
    expect(screen.getByText("E. Emegha")).toBeInTheDocument();
  });

  it("applies an arrival with arrival-specific confirmation copy", async () => {
    renderWithProviders(<AdminRealWorldMovesPage />);
    const row = (await screen.findByText("E. Emegha")).closest("tr")!;
    await userEvent.click(within(row).getByRole("button", { name: "Apply" }));
    expect(askReason).toHaveBeenCalledWith(expect.objectContaining({
      title: "Register E. Emegha at Chelsea",
      confirmLabel: "Register player",
    }));
    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith("/admin/real-world-moves/apply", {
        player_ids: ["arr-1"],
        reason: "Confirmed summer arrival",
      }),
    );
  });
});

describe("AdminRealWorldMovesPage loans (TX-23)", () => {
  const loanOut = {
    ...payload.mismatches[0], player_id: "dep-loan", name: "Lent Lenny", kind: "loan",
    real_club: "Ajax", case: "moved",
  };
  beforeEach(() => {
    api.get.mockReset().mockResolvedValue({ data: { ...payload, mismatches: [...payload.mismatches, loanOut] } });
    api.post.mockReset().mockResolvedValue({ data: { recorded: [{ player_id: "x", name: "x" }], skipped: [] } });
    addToast.mockReset();
  });

  it("records an inbound loan with the wage the borrowing club pays", async () => {
    renderWithProviders(<AdminRealWorldMovesPage />);
    const row = (await screen.findByText("Loaned Leo")).closest("tr")!;
    await userEvent.click(within(row).getByRole("button", { name: "Record loan" }));
    const dialog = await screen.findByRole("dialog", { name: "Record loan for Loaned Leo" });
    await userEvent.type(within(dialog).getByLabelText(/Weekly wage Chelsea pays/), "40000");
    await userEvent.type(within(dialog).getByLabelText("Reason"), "Season-long loan confirmed");
    await userEvent.click(within(dialog).getByRole("button", { name: "Record loan" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/admin/real-world-moves/arr-loan/record-loan",
      expect.objectContaining({ loanee_wage_weekly: 40000, reason: "Season-long loan confirmed" }),
    ));
  });

  it("lists several loans for checking before recording them", async () => {
    renderWithProviders(<AdminRealWorldMovesPage />);
    await userEvent.click(await screen.findByLabelText("Select Loaned Leo"));
    await userEvent.click(screen.getByLabelText("Select Lent Lenny"));
    await userEvent.click(screen.getByRole("button", { name: "Record 2 loans" }));
    const dialog = await screen.findByRole("dialog", { name: "Record 2 loans" });
    await userEvent.type(within(dialog).getByLabelText("Reason"), "Loans confirmed");
    await userEvent.click(within(dialog).getByRole("button", { name: "Check the loans" }));
    expect(api.post).not.toHaveBeenCalled();
    const list = within(dialog).getByRole("list", { name: "Loans to record" });
    expect(within(list).getByText("Loaned Leo")).toBeInTheDocument();
    expect(within(list).getByText("Lent Lenny")).toBeInTheDocument();
    expect(within(list).getByText(/record this loan on its own/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Record 2 loans" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/admin/real-world-moves/record-loans",
      expect.objectContaining({ player_ids: ["arr-loan", "dep-loan"], reason: "Loans confirmed" }),
    ));
  });
});
