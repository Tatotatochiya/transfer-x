import { afterEach, describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";

import { renderWithProviders } from "../../test/utils";
import { useAuthStore } from "../../store/auth";
import type { User } from "../../types/api";
import TwoFactorPrompt from "./TwoFactorPrompt";

const base: User = { id: "u", email: "o@club.com", is_active: true, is_superuser: false, user_type: "CLUB", created_at: "" };

function renderAt(path: string) {
  return renderWithProviders(
    <Routes>
      <Route path="/account" element={<><TwoFactorPrompt /><p>Account page</p></>} />
      <Route path="*" element={<><TwoFactorPrompt /><p>Other page</p></>} />
    </Routes>,
    { initialPath: path },
  );
}

describe("TwoFactorPrompt (TX-05)", () => {
  afterEach(() => useAuthStore.setState({ user: null }));

  it("asks an owner to set it up by a date, and says nothing to anyone else", () => {
    useAuthStore.setState({ user: { ...base, two_factor_needed: true, two_factor_required_from: "2027-01-05T10:00:00Z" } });
    renderAt("/dashboard");
    expect(screen.getByText(/Set up two-factor sign-in by/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Set it up" })).toHaveAttribute("href", "/account#two-factor");
  });

  it("is silent once it's on, or when the role doesn't need it", () => {
    useAuthStore.setState({ user: { ...base, two_factor_needed: true, two_factor_enabled: true } });
    const { unmount } = renderAt("/dashboard");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    unmount();
    useAuthStore.setState({ user: { ...base, two_factor_needed: false } });
    renderAt("/dashboard");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("goes to set-up once it's required", () => {
    useAuthStore.setState({ user: { ...base, two_factor_needed: true, two_factor_required: true } });
    renderAt("/dashboard");
    expect(screen.getByText("Account page")).toBeInTheDocument();
    expect(screen.getByText(/to keep using TransferEx/)).toBeInTheDocument();
  });
});
