import { describe, expect, it } from "vitest";
import { windowLine } from "./windowLine";
import type { TransferWindowStatus } from "../../types/api";

const NOW = Date.parse("2026-12-01T12:00:00Z");
const day = 86_400_000;
const win = (name: string, opens: number, closes: number) => ({
  id: name, name, country: "England", opens_at: new Date(NOW + opens).toISOString(), closes_at: new Date(NOW + closes).toISOString(),
}) as unknown as TransferWindowStatus["current_window"];
const status = (over: Partial<TransferWindowStatus>): TransferWindowStatus => ({
  enforced: true, is_open: false, country: "England", current_window: null, next_window: null, ...over,
});

describe("windowLine", () => {
  it("says nothing when windows aren't enforced", () => {
    expect(windowLine(status({ enforced: false }), NOW)).toBeNull();
    expect(windowLine(undefined, NOW)).toBeNull();
  });

  it("counts down to the open window's close", () => {
    expect(windowLine(status({ is_open: true, current_window: win("Winter window", -10 * day, 12 * day + 3600_000) }), NOW))
      .toBe("Winter window closes in 12 days");
    expect(windowLine(status({ is_open: true, current_window: win("Winter window", -10 * day, 5 * 3600_000) }), NOW))
      .toBe("Winter window closes in 5 hours");
  });

  it("names the next window when it's closed", () => {
    expect(windowLine(status({ next_window: win("January window", 32 * day + 60_000, 60 * day) }), NOW))
      .toBe("January window opens in 32 days");
  });

  it("is just closed with no next window", () => {
    expect(windowLine(status({}), NOW)).toBe("Window closed");
  });
});
