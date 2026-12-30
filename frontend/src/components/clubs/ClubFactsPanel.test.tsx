import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import ClubFactsPanel from "./ClubFactsPanel";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const facts = [
  { key: "contracts", text: "2 contracts end within a year", note: "We know the end date for 20 of 25 players.",
    players: [{ id: "p1", name: "Sam Hale", position: "DEF", detail: "Ends 30 Jun 2027" }, { id: "p2", name: "Ola Berg", position: "MID", detail: "Ends 30 Jun 2027" }] },
  { key: "left", text: "1 player left in the last 12 months", note: null,
    players: [{ id: "p3", name: "Teo Marsh", position: "FWD", detail: "To Thornmere, Aug 2026" }] },
];

describe("ClubFactsPanel", () => {
  beforeEach(() => { api.get.mockReset().mockResolvedValue({ data: { facts } }); });

  it("shows each fact closed, and opens the players behind one at a time", async () => {
    renderWithProviders(<ClubFactsPanel clubId="c1" />);
    const contracts = await screen.findByRole("button", { name: /2 contracts end within a year/ });
    expect(api.get).toHaveBeenCalledWith("/clubs/c1/facts");
    expect(contracts).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("link")).not.toBeInTheDocument();

    await userEvent.click(contracts);
    expect(screen.getByText("We know the end date for 20 of 25 players.")).toBeVisible();
    expect(screen.getAllByRole("link").map((a) => a.textContent)).toEqual(["Sam Hale", "Ola Berg"]);
    expect(screen.getByRole("link", { name: "Sam Hale" })).toHaveAttribute("href", "/players/market/p1");

    await userEvent.click(screen.getByRole("button", { name: /1 player left/ }));
    expect(contracts).toHaveAttribute("aria-expanded", "false");
    const row = screen.getByRole("link").closest("li")!;
    expect(within(row).getByText("To Thornmere, Aug 2026")).toBeVisible();
  });

  it.each([["there's nothing to say", () => Promise.resolve({ data: { facts: [] } })], ["they can't be loaded", () => Promise.reject(new Error("down"))]])(
    "shows nothing when %s", async (_, reply) => {
      api.get.mockImplementation(reply);
      const { container } = renderWithProviders(<ClubFactsPanel clubId="c1" />);
      await waitFor(() => expect(api.get).toHaveBeenCalled());
      expect(container.querySelector("section")).toBeNull();
    });
});
