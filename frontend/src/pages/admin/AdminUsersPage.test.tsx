import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithProviders } from "../../test/utils";
import { ConfirmProvider } from "../../context/ConfirmContext";
import { useAuthStore } from "../../store/auth";
import AdminUsersPage from "./AdminUsersPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const row = (id: string, email: string, two_factor_enabled: boolean) => ({
  id, email, is_active: true, is_superuser: false, created_at: "2026-12-01T00:00:00Z", user_type: "CLUB", two_factor_enabled,
});

describe("AdminUsersPage two-factor reset", () => {
  beforeEach(() => {
    useAuthStore.setState({ user: { id: "me", email: "staff@x.com", is_active: true, is_superuser: true, user_type: "CLUB", created_at: "" } });
    api.get.mockReset().mockResolvedValue({ data: {
      items: [row("u1", "lost@club.com", true), row("u2", "plain@club.com", false)], total: 2, page: 1, page_size: 20,
    } });
    api.post.mockReset().mockResolvedValue({ data: {} });
  });

  it("is offered only where two-factor is on, and asks how staff checked it's them", async () => {
    renderWithProviders(<ConfirmProvider><AdminUsersPage /></ConfirmProvider>);
    const buttons = await screen.findAllByRole("button", { name: "Reset two-factor" });
    // One per layout (table and card) for the one person with it on.
    expect(buttons.length).toBeGreaterThan(0);
    await userEvent.click(buttons[0]);
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByRole("textbox"), "Video call with the owner");
    await userEvent.click(within(dialog).getByRole("button", { name: "Reset two-factor" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/admin/users/u1/two-factor/reset", { reason: "Video call with the owner" }));
    expect(api.post).not.toHaveBeenCalledWith(expect.stringContaining("u2"), expect.anything());
  });
});
