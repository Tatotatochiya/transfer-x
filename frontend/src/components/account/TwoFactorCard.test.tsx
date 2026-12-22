import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithProviders } from "../../test/utils";
import { ToastProvider } from "../../context/ToastContext";
import { useAuthStore } from "../../store/auth";
import type { User } from "../../types/api";
import TwoFactorCard from "./TwoFactorCard";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const owner: User = {
  id: "u", email: "o@club.com", is_active: true, is_superuser: false, user_type: "CLUB", created_at: "",
  two_factor_needed: true, two_factor_enabled: false, two_factor_required_from: "2027-01-05T10:00:00Z",
};

describe("TwoFactorCard (TX-05)", () => {
  beforeEach(() => {
    useAuthStore.setState({ user: owner });
    api.get.mockReset().mockResolvedValue({ data: { ...owner, two_factor_enabled: true } });
    api.post.mockReset();
  });
  afterEach(() => useAuthStore.setState({ user: null }));

  it("sets up with a key and a code, then shows the recovery codes once", async () => {
    api.post
      .mockResolvedValueOnce({ data: { secret: "ABCDEFGHIJKLMNOP", otpauth_uri: "otpauth://totp/TransferEx:o" } })
      .mockResolvedValueOnce({ data: { recovery_codes: ["aaaa-bbbb", "cccc-dddd"] } });
    renderWithProviders(<ToastProvider><TwoFactorCard /></ToastProvider>);
    expect(screen.getByText(/Set it up by/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Set up two-factor" }));
    expect(await screen.findByText("ABCD EFGH IJKL MNOP")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "open it in your authenticator app" })).toHaveAttribute("href", "otpauth://totp/TransferEx:o");
    await userEvent.type(screen.getByLabelText("The six-digit code the app shows"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Turn on" }));
    await waitFor(() => expect(api.post).toHaveBeenLastCalledWith("/auth/2fa/enable", { code: "123456" }));
    expect(await screen.findByText("aaaa-bbbb")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "I've saved them" }));
    await waitFor(() => expect(useAuthStore.getState().user?.two_factor_enabled).toBe(true));
    // An owner's role needs it: there's no way to turn it off.
    expect(screen.queryByRole("button", { name: "Turn off" })).not.toBeInTheDocument();
  });
});
