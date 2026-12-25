import { expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import type { ClientAlert } from "../../types/api";
import { groupAlerts } from "./alertGroups";
import IntelligenceFeed from "./IntelligenceFeed";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), defaults: { baseURL: "" } }));
vi.mock("../../lib/api", () => ({ default: api }));

const inDays = (n: number) => new Date(Date.now() + n * 86_400_000).toISOString().slice(0, 10);
const alert = (name: string, days: number | null, value: number, over: Partial<ClientAlert> = {}): ClientAlert => ({
  id: name, mandate_id: `m-${name}`, agent_id: "a", player_id: name, alert_type: "CONTRACT_EXPIRY", severity: "AMBER",
  message: "", context: {}, is_read: true, created_at: "2026-12-20T09:00:00Z", player_name: name, player_position: "MID",
  contract_expiry: days == null ? null : inDays(days), value: String(value), ...over,
});

it("groups by how soon the contract ends, the most valuable client first (review R-16)", () => {
  const groups = groupAlerts([
    alert("cheap", 150, 1), alert("dear", 170, 50), alert("now", 10, 5), alert("far", 330, 99),
    alert("moved", null, 7, { alert_type: "VALUATION_CHANGE" }),
  ]);
  expect(groups.map((g) => [g.key, g.alerts.map((a) => a.id)])).toEqual([
    ["month", ["now"]], ["half", ["dear", "cheap"]], ["later", ["far"]], ["value", ["moved"]],
  ]);
});

it("opens the most pressing group and shows five of a long one", async () => {
  api.get.mockResolvedValue({ data: [
    ...Array.from({ length: 8 }, (_, i) => alert(`Player ${i}`, 60, (i + 1) * 1_000_000)), alert("Far Off", 300, 9),
  ] });
  renderWithProviders(<IntelligenceFeed />);
  const soon = await screen.findByRole("button", { name: /within 3 months 8 clients/ });
  expect(soon).toHaveAttribute("aria-expanded", "true");
  const rows = screen.getAllByRole("listitem");
  expect(rows).toHaveLength(5);
  expect(within(rows[0]).getByText("Player 7")).toBeInTheDocument();
  expect(within(rows[0]).getByText("£8M")).toBeInTheDocument();
  expect(screen.queryByText("Far Off")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show all 8" }));
  expect(screen.getAllByRole("listitem")).toHaveLength(8);
  await userEvent.click(screen.getByRole("button", { name: /ends later 1 client/ }));
  expect(screen.getByText("Far Off")).toBeInTheDocument();
});
