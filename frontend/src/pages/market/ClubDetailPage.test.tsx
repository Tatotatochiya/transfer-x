import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useAuthStore } from "../../store/auth";
import { renderWithProviders } from "../../test/utils";
import ClubDetailPage from "./ClubDetailPage";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("react-router-dom", async (original) => ({ ...(await original<object>()), useParams: () => ({ id: "c1" }) }));
vi.mock("../../components/fixtures/FixturesPanel", () => ({ default: () => null }));

beforeEach(() => api.get.mockReset().mockImplementation((url: string) => Promise.resolve({
  data: url === "/clubs/c1" ? { id: "c1", name: "Bramley Town", country: "England" } : { items: [], total: 0 },
})));
afterEach(() => useAuthStore.setState({ accessToken: null }));

it("tells a visitor to sign in for listings, not that there are none", async () => {
  renderWithProviders(<ClubDetailPage />);
  await userEvent.click(await screen.findByRole("tab", { name: "Listings" }));
  expect(screen.getByText("Sign in to see listings")).toBeInTheDocument();
  expect(api.get.mock.calls.map(([url]) => url)).not.toContain("/sales");
});

it("tells someone signed in when there are none", async () => {
  useAuthStore.setState({ accessToken: "t" });
  renderWithProviders(<ClubDetailPage />);
  await userEvent.click(await screen.findByRole("tab", { name: "Listings" }));
  expect(await screen.findByText("No open listings")).toBeInTheDocument();
});
