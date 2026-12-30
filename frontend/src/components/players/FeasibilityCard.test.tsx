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
const rows = () => screen.getAllByRole("listitem").map((li) => li.textContent);

describe("FeasibilityCard", () => {
  beforeEach(() => { api.get.mockReset().mockResolvedValue({ data: unlikely }); });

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
    api.get.mockResolvedValue({ data: { band: "CHALLENGING", parts } });
    renderWithProviders(<FeasibilityCard playerId="p1" />);
    expect(await screen.findByText("Challenging")).toBeInTheDocument();
    expect(rows()).toEqual(["AgainstNot listed, and we don't know when his contract ends"]);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows nothing when there's no answer for him", async () => {
    api.get.mockResolvedValue({ data: null });
    const { container } = renderWithProviders(<FeasibilityCard playerId="p1" />);
    await waitFor(() => expect(container.querySelector("section")).toBeNull());
  });

  it("says when it couldn't check, and tries again", async () => {
    api.get.mockRejectedValue(new Error("down"));
    renderWithProviders(<FeasibilityCard playerId="p1" />);
    const again = await screen.findByRole("button", { name: "Try again" });
    api.get.mockResolvedValue({ data: unlikely });
    await userEvent.click(again);
    expect(await screen.findByText("Unlikely")).toBeInTheDocument();
  });
});
