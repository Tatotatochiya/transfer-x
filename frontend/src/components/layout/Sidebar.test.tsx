import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithProviders } from "../../test/utils";
import Sidebar from "./Sidebar";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const auth = vi.hoisted(() => ({
  value: {
    user: { email: "owner@club.test", is_superuser: false },
    isAuthenticated: true as boolean,
    userType: "CLUB" as string | null,
    hasClub: true as boolean,
    isStaffAccount: false as boolean,
    logout: vi.fn(),
  },
}));
vi.mock("../../hooks/useAuth", () => ({ useAuth: () => auth.value }));

const caps = vi.hoisted(() => ({ can: (_c: string): boolean => true, role: "OWNER" }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => caps }));
vi.mock("../../hooks/useIdentity", () => ({
  useIdentity: () => ({ role: "CLUB", name: "Riverside Athletic", subLabel: null, crestUrl: null, isSuperuser: false }),
}));
const dashboard = vi.hoisted(() => ({ waiting: [] as { kind: string }[] }));
vi.mock("../../hooks/useClubDashboard", async (orig) => ({
  ...(await orig<typeof import("../../hooks/useClubDashboard")>()),
  useClubDashboard: () => ({ data: { waiting_on_you: dashboard.waiting } }),
}));
const toLite = vi.hoisted(() => vi.fn());
vi.mock("../../hooks/usePreferences", () => ({ useUpdatePreferences: () => ({ mutate: toLite, isPending: false }) }));
const navigate = vi.hoisted(() => vi.fn());
vi.mock("react-router-dom", async (orig) => ({
  ...(await orig<typeof import("react-router-dom")>()),
  useNavigate: () => navigate,
}));

function renderSidebar(path = "/dashboard") {
  return renderWithProviders(<Sidebar mobileOpen={false} onMobileClose={() => {}} />, { initialPath: path });
}

describe("Sidebar", () => {
  beforeEach(() => {
    api.get.mockReset();
    api.get.mockResolvedValue({ data: { count: 0 } });
    auth.value = { ...auth.value, userType: "CLUB", isAuthenticated: true, hasClub: true, isStaffAccount: false };
    caps.can = () => true;
    caps.role = "OWNER";
    dashboard.waiting = [];
    toLite.mockReset();
    navigate.mockReset();
    auth.value.logout = vi.fn().mockResolvedValue(undefined);
  });

  it("counts unread conversations in grey on Messages, apart from what's waiting on you", async () => {
    api.get.mockResolvedValue({ data: { count: 4 } });
    renderSidebar();
    const count = await screen.findByLabelText("4 unread");
    expect(count).toHaveClass("bg-text-secondary");
    expect(count.closest("a")).toHaveAttribute("href", "/messages");
    expect(api.get).toHaveBeenCalledWith("/conversations/unread-count");
  });

  it("asks for no messages for an account without a club", () => {
    auth.value = { ...auth.value, hasClub: false };
    renderSidebar();
    expect(api.get).not.toHaveBeenCalledWith("/conversations/unread-count");
  });

  it.each(["AGENT", "PLAYER"])("gives an account of type %s its own Messages, with the count", async (userType) => {
    api.get.mockResolvedValue({ data: { count: 2 } });
    auth.value = { ...auth.value, userType, hasClub: false };
    renderSidebar();
    expect((await screen.findByLabelText("2 unread")).closest("a")).toHaveAttribute("href", "/messages");
  });

  it("keeps every club item and its label, and hides gated ones without the capability", () => {
    renderSidebar();
    for (const label of ["Dashboard", "Transfers", "Messages", "Ask TransferEx", "Browse players", "Shortlists", "Recent transfers", "My Club", "Finance", "Team", "Approvals"]) {
      expect(screen.getAllByRole("link", { name: new RegExp(`^${label}`) }).length).toBeGreaterThan(0);
    }
    // The Transfers board replaced the separate offer, listing, deal and enquiry lists.
    for (const gone of ["Transfers in progress", "Enquiries", "My Offers", "Offers Received", "My Listings", "Listings"]) {
      expect(screen.queryByRole("link", { name: new RegExp(`^${gone}`) })).not.toBeInTheDocument();
    }
    // Words only. The one icon left is the account button's chevron.
    expect(document.querySelectorAll("nav svg")).toHaveLength(0);
    // Alerts are in the top bar; Settings and Lite moved into the account menu.
    expect(screen.queryByRole("link", { name: "Settings" })).not.toBeInTheDocument();
  });

  it("hides Team and Approvals for a scout", () => {
    caps.can = () => false;
    caps.role = "SCOUT";
    renderSidebar();
    expect(screen.queryByRole("link", { name: "Team" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Approvals" })).not.toBeInTheDocument();
  });

  it("puts waiting counts on the route each kind belongs to", () => {
    // Transfers work all counts on the Transfers board (product ADR 0008).
    dashboard.waiting = [{ kind: "offer" }, { kind: "deal" }, { kind: "enquiry" }, { kind: "approval" }];
    renderSidebar();
    const board = screen.getAllByRole("link").find((a) => a.getAttribute("href") === "/board");
    expect(board).toContainElement(screen.getByLabelText("3 waiting on you"));
    expect(screen.getByRole("link", { name: /Approvals/ })).toContainElement(screen.getByLabelText("1 waiting on you"));
  });

  it("marks the active page with a tint and a bar, and counts in blue", () => {
    dashboard.waiting = [{ kind: "offer" }];
    renderSidebar("/board");
    expect(screen.getByRole("link", { name: /^Transfers/ })).toHaveClass("bg-accent-bg", "text-selected-text", "before:bg-accent");
    expect(screen.getByRole("link", { name: "Dashboard" })).not.toHaveClass("bg-accent-bg");
    expect(screen.getByLabelText("1 waiting on you")).toHaveClass("bg-accent", "text-on-accent");
  });

  it("has Sell a player, for the drawer only, for a club that can trade", () => {
    renderSidebar();
    expect(screen.getByRole("link", { name: "Sell a player" })).toHaveClass("lg:hidden");
  });

  describe("account menu", () => {
    it("opens on click, closes on Escape and returns focus to the button", async () => {
      renderSidebar();
      const button = screen.getByRole("button", { name: /Riverside Athletic/ });
      await userEvent.click(button);
      expect(screen.getByRole("menu")).toBeInTheDocument();
      expect(button).toHaveAttribute("aria-expanded", "true");
      screen.getAllByRole("menuitem")[0].focus();
      await userEvent.keyboard("{Escape}");
      expect(screen.queryByRole("menu")).not.toBeInTheDocument();
      expect(button).toHaveFocus();
    });

    it("closes on an outside click", async () => {
      renderSidebar();
      await userEvent.click(screen.getByRole("button", { name: /Riverside Athletic/ }));
      fireEvent.mouseDown(document.body);
      expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    });

    it("opens from the keyboard on the first item, and arrows, Home and End move", async () => {
      renderSidebar();
      screen.getByRole("button", { name: /Riverside Athletic/ }).focus();
      await userEvent.keyboard("{ArrowUp}");
      const items = screen.getAllByRole("menuitem");
      expect(items.map((i) => i.textContent)).toEqual(["Settings", "Notification settings", "Switch to Lite mode", "Log out"]);
      await waitFor(() => expect(items[0]).toHaveFocus());
      await userEvent.keyboard("{ArrowDown}");
      expect(items[1]).toHaveFocus();
      await userEvent.keyboard("{End}");
      expect(items[3]).toHaveFocus();
      await userEvent.keyboard("{ArrowDown}");
      expect(items[0]).toHaveFocus();
      await userEvent.keyboard("{ArrowUp}");
      expect(items[3]).toHaveFocus();
      await userEvent.keyboard("{Home}");
      expect(items[0]).toHaveFocus();
    });

    it("stops Escape there, so the drawer behind it stays open", async () => {
      // The drawer's focus trap listens on the document, like this.
      const drawerEscape = vi.fn();
      const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") drawerEscape(); };
      document.addEventListener("keydown", onKey);
      try {
        renderSidebar();
        await userEvent.click(screen.getByRole("button", { name: /Riverside Athletic/ }));
        screen.getAllByRole("menuitem")[0].focus();
        await userEvent.keyboard("{Escape}");
        expect(drawerEscape).not.toHaveBeenCalled();
        // With the menu closed, Escape reaches the drawer as before.
        await userEvent.keyboard("{Escape}");
        expect(drawerEscape).toHaveBeenCalledTimes(1);
      } finally {
        document.removeEventListener("keydown", onKey);
      }
    });

    it("links notification settings to the section on the account page", async () => {
      renderSidebar();
      await userEvent.click(screen.getByRole("button", { name: /Riverside Athletic/ }));
      expect(screen.getByRole("menuitem", { name: "Notification settings" })).toHaveAttribute("href", "/account#notifications");
    });

    it("switches a club to Lite mode", async () => {
      renderSidebar();
      await userEvent.click(screen.getByRole("button", { name: /Riverside Athletic/ }));
      await userEvent.click(screen.getByRole("menuitem", { name: "Switch to Lite mode" }));
      expect(toLite).toHaveBeenCalledWith({ lite_mode: true }, expect.anything());
    });

    it("offers no Lite mode to an agent", async () => {
      auth.value = { ...auth.value, userType: "AGENT" };
      renderSidebar();
      await userEvent.click(screen.getByRole("button", { name: /Riverside Athletic/ }));
      expect(screen.queryByRole("menuitem", { name: "Switch to Lite mode" })).not.toBeInTheDocument();
    });

    it("logs out and goes to the login page", async () => {
      renderSidebar();
      await userEvent.click(screen.getByRole("button", { name: /Riverside Athletic/ }));
      await userEvent.click(screen.getByRole("menuitem", { name: "Log out" }));
      expect(auth.value.logout).toHaveBeenCalled();
      await waitFor(() => expect(navigate).toHaveBeenCalledWith("/login"));
    });
  });

  it("shows Login instead of the account menu when signed out", () => {
    auth.value = { ...auth.value, isAuthenticated: false, userType: null };
    renderSidebar("/players/market");
    expect(screen.getByRole("link", { name: "Login" })).toHaveAttribute("href", "/login");
    expect(screen.queryByRole("button", { name: /Riverside Athletic/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Notifications/ })).not.toBeInTheDocument();
  });

  it("gives a TransferEx staff account the admin pages, not a club's nav", async () => {
    auth.value = { ...auth.value, hasClub: false, isStaffAccount: true };
    renderSidebar("/admin");
    for (const label of ["Overview", "Users", "Clubs", "Real-world moves", "Demo", "Audit log", "Health", "Verification"]) {
      expect(screen.getByRole("link", { name: new RegExp(`^${label}`) })).toBeInTheDocument();
    }
    expect(screen.queryByRole("link", { name: /^My Club/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Finance/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Riverside Athletic/ }));
    expect(screen.queryByRole("menuitem", { name: "Switch to Lite mode" })).not.toBeInTheDocument();
  });
});
