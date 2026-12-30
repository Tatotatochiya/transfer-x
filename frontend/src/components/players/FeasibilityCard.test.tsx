import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import FeasibilityCard from "./FeasibilityCard";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const part = (key: string, helps: string, reason: string, over = {}) => ({ key, helps, reason, known: true, limits: false, ...over });
const unlikely = {
  band: "UNLIKELY",
  parts: [
    part("availability", "against", "Not listed, with 3.5 years left on his contract", { limits: true }),
    part("importance", "against", "Plays 88% of league minutes", { limits: true }),
    part("affordability", "for", "His £20m model value is 25% of your remaining transfer budget"),
    part("rivalry", "neutral", "Leeds are in your league"),
    part("pull", "neutral", "We can't compare the two clubs' levels", { known: false }),
  ],
};
/** The card's own answer, with nothing to say about his club unless given. */
const answer = (data: unknown, club: unknown = null) =>
  api.get.mockImplementation((url: string) => Promise.resolve({ data: url.endsWith("/club-facts") ? club : data }));
const rows = () => screen.getAllByRole("listitem").map((li) => li.textContent);

describe("FeasibilityCard", () => {
  beforeEach(() => { api.get.mockReset(); answer(unlikely); });

  it("leads with the band in words and the three strongest reasons, with no percentage of its own", async () => {
    renderWithProviders(<FeasibilityCard playerId="p1" />);
    expect(await screen.findByText("Unlikely")).toHaveClass("text-headline");
    expect(api.get).toHaveBeenCalledWith("/players/p1/feasibility");
    expect(rows()).toEqual([
      "AgainstNot listed, with 3.5 years left on his contract", "AgainstPlays 88% of league minutes",
      "ForHis £20m model value is 25% of your remaining transfer budget"]);
    expect(screen.getByRole("heading")).toHaveTextContent(/^Can we sign him\?$/);
  });

  it("opens the rest, saying what isn't known", async () => {
    renderWithProviders(<FeasibilityCard playerId="p1" />);
    await userEvent.click(await screen.findByRole("button", { name: "All reasons" }));
    expect(rows().slice(3)).toEqual(["NeutralLeeds are in your league", "Not knownWe can't compare the two clubs' levels"]);
    await userEvent.click(screen.getByRole("button", { name: "Fewer reasons" }));
    expect(rows()).toHaveLength(3);
  });

  it("shows an obstacle first even when part of it isn't known", async () => {
    const parts = [part("availability", "against", "Not listed, and we don't know when his contract ends", { known: false, limits: true })];
    answer({ band: "CHALLENGING", parts });
    renderWithProviders(<FeasibilityCard playerId="p1" />);
    expect(await screen.findByText("Challenging")).toBeInTheDocument();
    expect(rows()).toEqual(["AgainstNot listed, and we don't know when his contract ends"]);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows nothing when there's no answer for him", async () => {
    answer(null);
    const { container } = renderWithProviders(<FeasibilityCard playerId="p1" />);
    await waitFor(() => expect(container.querySelector("section")).toBeNull());
  });

  it("says when it couldn't check, and tries again", async () => {
    api.get.mockRejectedValue(new Error("down"));
    renderWithProviders(<FeasibilityCard playerId="p1" />);
    const again = await screen.findByRole("button", { name: "Try again" });
    answer(unlikely);
    await userEvent.click(again);
    expect(await screen.findByText("Unlikely")).toBeInTheDocument();
  });

  it("adds what we know about his club, under the reasons", async () => {
    answer(unlikely, { club_name: "Leeds", lines: ["2 defenders joined in the last 12 months", "1 other defender has a contract ending within a year"] });
    renderWithProviders(<FeasibilityCard playerId="p1" />);
    expect(await screen.findByRole("heading", { name: "At Leeds" })).toBeInTheDocument();
    expect(rows().slice(3)).toEqual(["2 defenders joined in the last 12 months", "1 other defender has a contract ending within a year"]);
  });

  it("still answers when his club's facts can't be loaded", async () => {
    api.get.mockImplementation((url: string) => url.endsWith("/club-facts") ? Promise.reject(new Error("down")) : Promise.resolve({ data: unlikely }));
    renderWithProviders(<FeasibilityCard playerId="p1" />);
    expect(await screen.findByText("Unlikely")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 3 })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });
});
