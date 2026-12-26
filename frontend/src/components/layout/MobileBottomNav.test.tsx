import { beforeEach, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import MobileBottomNav, { hasBottomTabs } from "./MobileBottomNav";

const wide = vi.hoisted(() => ({ value: false, query: "" }));
vi.mock("../../hooks/useMediaQuery", () => ({ useMediaQuery: (q: string) => { wide.query = q; return wide.value; } }));
const height = () => document.documentElement.style.getPropertyValue("--bottom-nav-h");

beforeEach(() => { wide.value = false; });

it("says how tall it is while it shows, so what's pinned to the bottom sits above it (review R-09)", () => {
  const phone = renderWithProviders(<MobileBottomNav transfersWaiting={0} />);
  expect(height()).toContain("45px");
  expect(wide.query).toBe("(min-width: 1024px)");
  phone.unmount();
  expect(height()).toBe("");
  wide.value = true;
  renderWithProviders(<MobileBottomNav transfersWaiting={0} />);
  expect(height()).toBe("");
});

it("is five words, with the active one marked and the count on Transfers", () => {
  renderWithProviders(<MobileBottomNav transfersWaiting={3} />, { initialPath: "/board" });
  expect(screen.getAllByRole("link").map((l) => l.textContent)).toEqual(["Home", "Transfers3", "Market", "Club", "Ask"]);
  expect(document.querySelector("svg")).toBeNull();
  const active = screen.getByRole("link", { current: "page" });
  expect(active).toContainElement(screen.getByLabelText("3 waiting on you"));
  expect(active).toHaveClass("before:bg-accent", "min-h-11");
});

it("is hidden on an offer, a deal, a player and an open conversation, which have their own buttons and a Back link", () => {
  for (const path of ["/offers/abc", "/deals/abc", "/deals/abc/", "/players/market/abc", "/messages/offer/abc"]) expect(hasBottomTabs(path)).toBe(false);
  for (const path of ["/offers/new", "/players/market", "/dashboard", "/messages", "/board", "/sales/abc", "/club/finance", "/deals/abc/print"]) {
    expect(hasBottomTabs(path)).toBe(true);
  }
});
