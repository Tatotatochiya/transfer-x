import { describe, expect, it } from "vitest";
import { timeLabel, timeTone } from "./timeLeft";

const NOW = new Date("2026-08-29T12:00:00Z").getTime();
const H = 3600;
const at = (seconds: number) => new Date(NOW + seconds * 1000).toISOString();

describe("timeTone", () => {
  it("is urgent under 24 hours or passed, soon under 72, then plain", () => {
    expect([-1, 60, 24 * H - 1].map((s) => timeTone(at(s), NOW))).toEqual(["urgent", "urgent", "urgent"]);
    expect([24 * H, 72 * H - 1].map((s) => timeTone(at(s), NOW))).toEqual(["soon", "soon"]);
    expect([72 * H, 900 * H].map((s) => timeTone(at(s), NOW))).toEqual(["plain", "plain"]);
  });
});

describe("timeLabel", () => {
  it("rounds down, in one unit", () => {
    const text = (s: number) => timeLabel(at(s), { now: NOW });
    expect([20, 45 * 60 + 59, H, 24 * H - 1, 24 * H, 48 * H - 1, 71 * H, 12 * 24 * H].map(text)).toEqual(
      ["1m left", "45m left", "1h left", "23h left", "1 day left", "1 day left", "2 days left", "12 days left"]);
    expect(text(0)).toBe("Time's up");
  });

  it("says whose time it is on a row that groups several offers", () => {
    expect(timeLabel(at(23.5 * H), { first: true, now: NOW })).toBe("First ends in 23h");
    expect(timeLabel(at(-1), { first: true, now: NOW })).toBe("Time's up");
  });
});
