import { afterEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import TimeTag, { Tag } from "./TimeTag";

const NOW = new Date("2026-08-29T12:00:00Z").getTime();
const at = (hours: number) => new Date(NOW + hours * 3_600_000).toISOString();

describe("TimeTag", () => {
  afterEach(() => vi.useRealTimers());

  it("is coloured by the time left, with the exact time as its title, and keeps counting", () => {
    vi.useFakeTimers({ now: NOW });
    render(<TimeTag at={at(24)} />);
    expect(screen.getByText("1 day left")).toHaveClass("bg-tag-soon-bg", "tag-shape");
    expect(screen.getByText("1 day left").title).toMatch(/Sun,? 30 Aug 2026/);
    act(() => { vi.advanceTimersByTime(60_000); });
    expect(screen.getByText("23h left")).toHaveClass("bg-tag-urgent-bg");
  });

  it("is plain text when it's someone else's move", () => {
    vi.useFakeTimers({ now: NOW });
    render(<TimeTag at={at(5)} yours={false} />);
    expect(screen.getByText("5h left").className).not.toMatch(/bg-|tag-shape/);
  });

  it("is never focusable, since its shape would hide the ring", () => {
    render(<Tag tone="act">For sale</Tag>);
    expect(screen.getByText("For sale").tagName).toBe("SPAN");
    expect(screen.getByText("For sale")).not.toHaveAttribute("tabindex");
  });
});
