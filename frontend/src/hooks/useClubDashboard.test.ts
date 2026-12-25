import { expect, it } from "vitest";
import { transfersWaiting } from "./useClubDashboard";
import type { DashboardItem } from "../types/api";

it("counts transfers waiting, not approvals", () => {
  const items = ["offer", "deal", "enquiry", "approval"].map((kind) => ({ kind })) as DashboardItem[];
  expect(transfersWaiting(items)).toBe(3);
  expect(transfersWaiting(undefined)).toBe(0);
});
