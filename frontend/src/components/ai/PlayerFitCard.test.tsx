import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import { PlayerFitCard } from "./PlayerFitCard";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const fit = {
  verdict: "UPGRADE", reason: "Chelsea have 14 midfielders, 3 in better form.",
  points_for: ["2 goals and 3 assists in 527 minutes"], points_against: ["Only 8 appearances to judge from"], cached: false,
};

describe("PlayerFitCard", () => {
  beforeEach(() => { api.get.mockReset().mockResolvedValue({ data: fit }); });

  it("asks nothing until it's pressed", () => {
    renderWithProviders(<PlayerFitCard playerId="p1" />);
    expect(screen.getByRole("button", { name: "Check squad fit" })).toBeInTheDocument();
    expect(api.get).not.toHaveBeenCalled();
  });

  it("leads with a verdict in words, then the reason and the points, with no score", async () => {
    const { container } = renderWithProviders(<PlayerFitCard playerId="p1" />);
    await userEvent.click(screen.getByRole("button", { name: "Check squad fit" }));
    expect(await screen.findByText("An upgrade, not a need")).toHaveClass("text-headline");
    expect(api.get).toHaveBeenCalledWith("/ai/player-fit/p1");
    expect(screen.getByText(fit.reason)).toBeInTheDocument();
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "For2 goals and 3 assists in 527 minutes", "AgainstOnly 8 appearances to judge from"]);
    expect(screen.getByRole("heading")).toHaveTextContent("Squad fit · written by AI");
    expect(container.textContent).not.toMatch(/✦|\/ 100/);
  });

  it("has no empty list when no point is worth making", async () => {
    api.get.mockResolvedValue({ data: { ...fit, verdict: "FILLS_A_GAP", points_for: [], points_against: [] } });
    renderWithProviders(<PlayerFitCard playerId="p1" />);
    await userEvent.click(screen.getByRole("button", { name: "Check squad fit" }));
    expect(await screen.findByText("Fills a gap")).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("says when it couldn't check, and tries again", async () => {
    api.get.mockRejectedValue({ response: { status: 502, data: { detail: "We couldn't check the fit just now. Try again in a minute." } } });
    renderWithProviders(<PlayerFitCard playerId="p1" />);
    await userEvent.click(screen.getByRole("button", { name: "Check squad fit" }));
    const again = await screen.findByRole("button", { name: "Try again" }, { timeout: 5000 });
    expect(screen.getByText(/Try again in a minute/)).toBeInTheDocument();
    api.get.mockResolvedValue({ data: fit });
    await userEvent.click(again);
    expect(await screen.findByText("An upgrade, not a need")).toBeInTheDocument();
  });
});
