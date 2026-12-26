import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import { PotentialBuyersPanel } from "./Assistant";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const answer = { summary: "Two clubs look short.", clubs: [{ club_id: "c1", club: "Leeds", reason: "Six midfielders." }] };
const serve = (available: boolean) => api.get.mockReset().mockImplementation((url: string) =>
  Promise.resolve({ data: url === "/ai/status" ? { available } : answer }));

describe("PotentialBuyersPanel", () => {
  beforeEach(() => serve(true));

  it("says the answer is written by AI, once there is one", async () => {
    renderWithProviders(<PotentialBuyersPanel playerId="p1" />);
    expect(screen.queryByText(/written by AI/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Find clubs" }));
    expect(await screen.findByText("Two clubs look short.")).toBeInTheDocument();
    expect(await screen.findByText(/written by AI/)).toBeInTheDocument();
  });

  it("doesn't claim that when the AI is off and the answer comes from rules", async () => {
    serve(false);
    renderWithProviders(<PotentialBuyersPanel playerId="p1" />);
    await userEvent.click(screen.getByRole("button", { name: "Find clubs" }));
    expect(await screen.findByText("Two clubs look short.")).toBeInTheDocument();
    expect(screen.queryByText(/written by AI/)).toBeNull();
  });
});
