import { expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { renderWithProviders } from "../../test/utils";
import PlayerComparePage from "./PlayerComparePage";

const api = vi.hoisted(() => ({ get: vi.fn(), defaults: { baseURL: "" } }));
vi.mock("../../lib/api", () => ({ default: api }));

const PLAYERS = [{ id: "p1", name: "Bukayo Saka" }, { id: "p2", name: "Cole Palmer" }];

function Where() {
  return <p data-testid="where">{useLocation().search}</p>;
}

it("with nobody chosen, both players can be searched for (review R-18)", async () => {
  api.get.mockImplementation((url: string, opts?: { params?: { q?: string } }) => {
    if (url === "/search") return Promise.resolve({ data: { players: PLAYERS.filter((p) => p.name.toLowerCase().includes(opts!.params!.q!.toLowerCase())) } });
    const found = PLAYERS.find((p) => url === `/players/market/${p.id}`);
    return Promise.resolve({ data: found ?? [] });
  });
  renderWithProviders(<Routes><Route path="/compare" element={<><PlayerComparePage /><Where /></>} /></Routes>, { initialPath: "/compare" });

  await userEvent.type(screen.getByLabelText("First player"), "saka");
  await userEvent.click(await screen.findByRole("button", { name: /Bukayo Saka/ }));
  expect(await screen.findByText("Bukayo Saka")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Second player"), "palmer");
  await userEvent.click(await screen.findByRole("button", { name: /Cole Palmer/ }));

  expect(screen.getByTestId("where")).toHaveTextContent("?a=p1&b=p2");
  expect(await screen.findByRole("table")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Compare other players" })).toHaveAttribute("href", "/compare");
});
