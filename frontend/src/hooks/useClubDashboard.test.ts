import { expect, it } from "vitest";
import { everythingWaiting, transfersWaiting } from "./useClubDashboard";
import type { DashboardItem } from "../types/api";

it("counts transfers waiting, not approvals", () => {
  const items = ["offer", "deal", "enquiry", "approval"].map((kind) => ({ kind, id: kind })) as DashboardItem[];
  expect(transfersWaiting(items)).toBe(3);
  expect(transfersWaiting(undefined)).toBe(0);
  expect(everythingWaiting(items)).toBe(4);
  expect(everythingWaiting(undefined)).toBe(0);
});

it("counts several offers for one of our players once", () => {
  const offers = ["a", "b", "c"].map((id) => ({ kind: "offer", side: "SELLING", player_id: "rice", id })) as DashboardItem[];
  const items = [...offers, { kind: "approval", id: "x" } as DashboardItem];
  expect([transfersWaiting(items), everythingWaiting(items)]).toEqual([1, 2]);
});
