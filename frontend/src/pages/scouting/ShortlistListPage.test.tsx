import { expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import ShortlistListPage from "./ShortlistListPage";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../context/ConfirmContext", () => ({ useConfirm: () => vi.fn() }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: () => true }) }));

it("keeps a card's menu small: it says More, and names the shortlist for screen readers only", async () => {
  api.get.mockResolvedValue({ data: [{ id: "s1", name: "Midfield", description: null, item_count: 2, updated_at: "2026-12-30T10:00:00Z" }] });
  renderWithProviders(<ShortlistListPage />);
  expect(await screen.findByRole("button", { name: "Actions for Midfield" })).toHaveTextContent(/^More$/);
});
