import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithProviders } from "../../test/utils";
import LoginPage from "./LoginPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api, refreshAccessToken: vi.fn() }));
vi.mock("../../lib/push", () => ({ unsubscribe: vi.fn(() => Promise.resolve()) }));

const me = { id: "u1", email: "sam@club.com", is_active: true, is_superuser: false, user_type: "AGENT", created_at: "" };

describe("LoginPage", () => {
  beforeEach(() => {
    api.get.mockReset().mockResolvedValue({ data: me });
    api.post.mockReset();
  });

  it("asks for the authenticator code when two-factor is on, then signs in (TX-05)", async () => {
    api.post
      .mockResolvedValueOnce({ data: { two_factor_challenge: "challenge-1" } })
      .mockResolvedValueOnce({ data: { access_token: "a", refresh_token: "r" } });
    renderWithProviders(<LoginPage />, { initialPath: "/login" });
    await userEvent.type(screen.getByLabelText("Email or username"), "sam@club.com");
    await userEvent.type(screen.getByLabelText("Password"), "password123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    const codeBox = await screen.findByLabelText("Code from your authenticator app");
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
    await userEvent.type(codeBox, "123456");
    await userEvent.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(api.post).toHaveBeenLastCalledWith("/auth/login/2fa", { challenge: "challenge-1", code: "123456" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/auth/me"));
  });

  it("says when sign-in is locked for a while", async () => {
    const err = Object.assign(new Error("429"), {
      isAxiosError: true, response: { status: 429, data: { detail: "Too many sign-in attempts. Wait 15 minutes, or reset your password." } },
    });
    api.post.mockRejectedValueOnce(err);
    renderWithProviders(<LoginPage />, { initialPath: "/login" });
    await userEvent.type(screen.getByLabelText("Email or username"), "sam");
    await userEvent.type(screen.getByLabelText("Password"), "nope");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText(/Too many sign-in attempts/)).toBeInTheDocument();
  });
});
