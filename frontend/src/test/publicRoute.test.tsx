import { beforeEach, expect, it, vi } from "vitest";
import { render, waitFor } from "@testing-library/react";

import App from "../App";
import { useAuthStore } from "../store/auth";

const h = vi.hoisted(() => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), defaults: { baseURL: "" } },
  refresh: vi.fn(),
}));
vi.mock("../lib/api", () => ({ default: h.api, refreshAccessToken: h.refresh }));

const asked = () => h.api.get.mock.calls.map((c) => c[0] as string);

beforeEach(() => {
  h.api.get.mockReset().mockImplementation((url: string) => Promise.resolve({
    data: url === "/auth/me" ? { id: "u", email: "buyer@example.com", user_type: "CLUB", is_superuser: false } : null }));
  window.history.pushState({}, "", "/clubs/c1");
});

it("a public page waits for the sign-in to be restored, so it isn't loaded as a visitor", async () => {
  let signedIn!: () => void;
  h.refresh.mockReset().mockReturnValue(new Promise<void>((resolve) => {
    signedIn = () => { useAuthStore.setState({ accessToken: "t" }); resolve(); };
  }));
  useAuthStore.setState({ accessToken: null, refreshToken: "r", user: null, isBootstrapping: true });
  render(<App />);
  await waitFor(() => expect(h.refresh).toHaveBeenCalled());
  expect(asked().filter((u) => u.startsWith("/clubs/"))).toEqual([]);
  signedIn();
  await waitFor(() => expect(asked()).toContain("/clubs/c1/players"), { timeout: 5000 });
}, 10_000);

it("a visitor doesn't wait", async () => {
  useAuthStore.setState({ accessToken: null, refreshToken: null, user: null, isBootstrapping: false });
  window.history.pushState({}, "", "/clubs/c2"); // the app keeps its cache between tests
  render(<App />);
  await waitFor(() => expect(asked()).toContain("/clubs/c2/players"), { timeout: 5000 });
}, 10_000);
