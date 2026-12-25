import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import { AlertsLink, NotificationBell } from "./Alerts";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

describe("Alerts", () => {
  beforeEach(() => { api.get.mockReset().mockResolvedValue({ data: { count: 0 } }); });

  it("the top bar's link has a grey count, capped at 99+", async () => {
    api.get.mockResolvedValue({ data: { count: 150 } });
    renderWithProviders(<AlertsLink />);
    const link = await screen.findByRole("link", { name: "Alerts, 150 unread" });
    expect(link).toHaveTextContent("Alerts 99+");
    expect(link).toHaveAttribute("href", "/notifications");
    expect(screen.getByText("99+")).toHaveClass("text-text-muted");
    expect(api.get).toHaveBeenCalledWith("/notifications/unread-count");
  });

  it("the bell says its count in its label, and isn't red", async () => {
    api.get.mockResolvedValue({ data: { count: 13 } });
    renderWithProviders(<NotificationBell />);
    expect(await screen.findByRole("link", { name: "Notifications, 13 unread" })).toHaveTextContent("13");
    expect(screen.getByText("13").className).not.toContain("danger");
  });

  it("neither has a count at zero, and both know the page they're on", async () => {
    renderWithProviders(<><AlertsLink /><NotificationBell /></>, { initialPath: "/notifications" });
    const link = await screen.findByRole("link", { name: "Alerts" });
    expect(link.textContent).toBe("Alerts");
    expect(link).toHaveAttribute("aria-current", "page");
    const bell = screen.getByRole("link", { name: "Notifications" });
    expect(bell.textContent).toBe("");
    expect(bell).toHaveAttribute("aria-current", "page");
  });
});
