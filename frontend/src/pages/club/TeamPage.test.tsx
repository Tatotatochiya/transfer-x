import { beforeEach, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ConfirmProvider } from "../../context/ConfirmContext";
import { ToastProvider } from "../../context/ToastContext";
import { renderWithProviders } from "../../test/utils";
import TeamPage from "./TeamPage";

const api = vi.hoisted(() => ({ get: vi.fn(), patch: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: () => true, isLoading: false }) }));

const LONG = "Alexandrina Featherstonehaugh-Wetherington";

beforeEach(() => {
  api.patch.mockReset().mockResolvedValue({ data: {} });
  api.get.mockReset().mockResolvedValue({ data: {
    staff: [{ id: "s1", name: LONG, email: "a@club.test", role: "SCOUT", is_lite_contact: false, created_at: "2026-12-01T09:00:00Z" }],
    invitations: [],
  } });
});

it("never cuts a name off, and says the role once, where it's changed", async () => {
  renderWithProviders(<ToastProvider><ConfirmProvider><TeamPage /></ConfirmProvider></ToastProvider>);
  expect(await screen.findByText(LONG)).not.toHaveClass("truncate");
  const role = screen.getByRole("combobox", { name: `Role for ${LONG}` });
  expect(role).toHaveValue("SCOUT");
  await userEvent.selectOptions(role, "FINANCE");
  expect(api.patch).toHaveBeenCalledWith("/clubs/me/staff/s1", { role: "FINANCE" });
});
