import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import App from "../../App";
import { useAuthStore } from "../../store/auth";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn(), defaults: { baseURL: "" } }));
vi.mock("../../lib/api", () => ({ default: api, refreshAccessToken: vi.fn() }));

function at(path: string) {
  window.history.pushState({}, "", path);
  return render(<App />);
}

function signOut() {
  useAuthStore.setState({ accessToken: null, refreshToken: null, user: null, isBootstrapping: false } as never);
}

function signIn() {
  useAuthStore.setState({
    accessToken: "t", refreshToken: "r", isBootstrapping: false,
    user: { id: "u", email: "agent@example.com", user_type: "AGENT", is_superuser: false },
  } as never);
}

describe("LandingPage routing", () => {
  beforeEach(() => {
    api.get.mockReset().mockResolvedValue({ data: null });
    signOut();
  });

  it("is what a signed-out visitor sees at /", async () => {
    at("/");
    expect(await screen.findByRole("link", { name: "TransferEx home" }, { timeout: 5000 })).toHaveAttribute("href", "#top");
    expect(window.location.pathname).toBe("/");
    // The title is set in an effect, just after the page renders: wait for it.
    await waitFor(() => expect(document.title).toBe("TransferEx · The digital transfer exchange for football"));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Bringing financial-market trading technology into the professional football transfer market.");
    // The OrderBook preview renders once (in the Hero only).
    expect(screen.getAllByText(/^Order book for Marcus Webb: three offers/)).toHaveLength(1);
    // Trust strip + PlatformOverview render instead of the old 12-card grid & repeated values.
    expect(screen.getByRole("region", { name: "Trust and governance" })).toBeInTheDocument();
    expect(screen.getByText("Direct price discovery")).toBeInTheDocument();
    expect(screen.getByText("Structured deal execution")).toBeInTheDocument();
    expect(screen.getByText("Budget & market intelligence")).toBeInTheDocument();
    // Vision & principles band with deal-party transparency and Community.
    expect(screen.getByRole("heading", { name: "Integrity" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Transparency" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Community" })).toBeInTheDocument();
    expect(screen.getByText(/never exposed externally/)).toBeInTheDocument();
    expect(screen.getByText("Our Vision")).toBeInTheDocument();
  }, 10_000);

  it("sends a signed-in user where they went before", async () => {
    signIn();
    at("/");
    await waitFor(() => expect(window.location.pathname).toBe("/agent/pipeline"));
    expect(screen.queryByRole("link", { name: "TransferEx home" })).toBeNull();
  });

  it("is at /welcome for anyone, signed in or not", async () => {
    signIn();
    at("/welcome");
    expect(await screen.findByRole("link", { name: "TransferEx home" }, { timeout: 5000 })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/welcome");
  }, 10_000);
  it("has a privacy notice at /privacy whose section links go back to the page", async () => {
    at("/privacy");
    expect(await screen.findByRole("heading", { level: 1, name: "Privacy" }, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText(/Twelve months from when you sent it/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "TransferEx home" })).toHaveAttribute("href", "/welcome");
    const sections = screen.getByRole("navigation", { name: "Sections" });
    expect(within(sections).getByRole("link", { name: "FAQ" })).toHaveAttribute("href", "/welcome#faq");
  }, 10_000);
});

describe("LandingPage header and footer", () => {
  beforeEach(() => {
    api.get.mockReset().mockResolvedValue({ data: null });
    signOut();
  });

  it("every Log in goes to /login, and the section links to their anchors", async () => {
    at("/welcome");
    await screen.findByRole("link", { name: "TransferEx home" }, { timeout: 5000 });
    const logins = screen.getAllByRole("link", { name: /^Log in/ });
    expect(logins.length).toBeGreaterThanOrEqual(2);
    logins.forEach((l) => expect(l).toHaveAttribute("href", "/login"));
    const nav = screen.getByRole("navigation", { name: "Sections" });
    expect(within(nav).getAllByRole("link").map((l) => l.getAttribute("href")))
      .toEqual(["#platform", "#who", "#faq"]);
    // In the form's fine print and the footer.
    screen.getAllByRole("link", { name: "Privacy" }).forEach((l) => expect(l).toHaveAttribute("href", "/privacy"));
    expect(screen.queryByRole("link", { name: /Terms|Cookies|Security|Careers/ })).toBeNull();
  }, 10_000);

  it("opens and closes the menu, saying so", async () => {
    at("/welcome");
    const button = await screen.findByRole("button", { name: "Open menu" }, { timeout: 5000 });
    expect(button).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(button);
    expect(screen.getByRole("button", { name: "Close menu" })).toHaveAttribute("aria-expanded", "true");
    const menu = document.getElementById("marketing-menu")!;
    expect(within(menu).getByRole("link", { name: "FAQ" })).toHaveAttribute("href", "#faq");
    await userEvent.keyboard("{Escape}");
    expect(document.getElementById("marketing-menu")).toBeNull();
    expect(screen.getByRole("button", { name: "Open menu" })).toHaveFocus();
  }, 10_000);
});
