import { expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ToastProvider } from "../../context/ToastContext";
import { renderWithProviders } from "../../test/utils";
import AgentDashboardPage from "./AgentDashboardPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

it("says why a mandate couldn't be revoked", async () => {
  const client = { mandate_id: "m1", player_id: "p1", player_name: "Danny Marlow", player_position: "MID", client_status: "ACTIVE" };
  api.get.mockImplementation((url: string) => Promise.resolve({ data: url === "/agents/me/players" ? [client]
    : url === "/agents/me/pipeline" ? { deals: [], deals_in_progress: 0 } : url === "/agents/me" ? { display_name: "Robin" } : [] }));
  api.post.mockRejectedValue({ response: { data: { detail: "He has a deal in progress" } } });
  renderWithProviders(<ToastProvider><AgentDashboardPage /></ToastProvider>);
  await userEvent.click(await screen.findByRole("button", { name: "Revoke" }));
  expect(await screen.findByText("He has a deal in progress")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Revoke" })).toBeEnabled();
});
