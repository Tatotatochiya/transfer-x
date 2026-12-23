import { expect, it, vi } from "vitest";
import { renderWithProviders } from "../../test/utils";
import MobileBottomNav from "./MobileBottomNav";

const wide = vi.hoisted(() => ({ value: false }));
vi.mock("../../hooks/useMediaQuery", () => ({ useMediaQuery: () => wide.value }));
const height = () => document.documentElement.style.getPropertyValue("--bottom-nav-h");

it("says how tall it is while it shows, so what's pinned to the bottom sits above it (review R-09)", () => {
  const phone = renderWithProviders(<MobileBottomNav yourMoveCount={0} />);
  expect(height()).toContain("51px");
  phone.unmount();
  expect(height()).toBe("");
  wide.value = true;
  renderWithProviders(<MobileBottomNav yourMoveCount={0} />);
  expect(height()).toBe("");
});
