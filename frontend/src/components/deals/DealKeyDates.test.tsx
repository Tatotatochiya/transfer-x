import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import DealKeyDates from "./DealKeyDates";
import type { Deal } from "../../types/api";
import type { RealWorld } from "./dealStatus";

const deal = (over: Partial<Deal> = {}) => ({ status: "IN_PROGRESS", expires_at: "2027-02-01T23:00:00", ...over }) as unknown as Deal;
const world = (over: Partial<RealWorld> = {}): RealWorld =>
  ({ hold: null, window: "The transfer window in England is closed.", window_opens_at: "2027-01-01T00:00:00", window_country: "England", ...over });
const show = (d = deal(), rw: RealWorld | undefined = world(), yours = false) => render(<DealKeyDates deal={d} realWorld={rw} yours={yours} />);
const rows = () => screen.getAllByRole("listitem").map((li) => li.textContent);

describe("DealKeyDates", () => {
  beforeEach(() => { vi.useFakeTimers(); vi.setSystemTime(new Date("2026-12-25T12:00:00")); });
  afterEach(() => vi.useRealTimers());

  it("lists today, the window and the day it collapses", () => {
    show();
    expect(rows()).toEqual([
      "Today25 December",
      "1 JanuaryEngland’s window opens. The deal can complete from here.",
      "1 February, 23:0038 days left. The deal collapses if it isn’t complete by then.",
    ]);
  });

  it("names no country when the window isn't one country's", () => {
    show(deal(), world({ window_country: null }));
    expect(rows()[1]).toBe("1 JanuaryThe transfer window opens. The deal can complete from here.");
  });

  it("doesn't promise completion while a real-world move holds it", () => {
    show(deal(), world({ hold: "He moved." }));
    expect(rows()[1]).toBe("1 JanuaryEngland’s window opens.");
  });

  it("gives the server's sentence when the next window has no date", () => {
    show(deal({ expires_at: null }), world({ window: "No date is set for the next one.", window_opens_at: null }));
    expect(rows()).toEqual(["Today25 December", "No date yetNo date is set for the next one."]);
  });

  it("leaves the window out while it's open, and the card out when nothing is dated or the deal is over", () => {
    const { rerender, container } = show(deal(), world({ window: null, window_opens_at: null }));
    expect(rows()).toHaveLength(2);
    rerender(<DealKeyDates deal={deal({ expires_at: null })} realWorld={undefined} yours />);
    expect(container).toBeEmptyDOMElement();
    rerender(<DealKeyDates deal={deal({ status: "COMPLETED" })} realWorld={world()} yours />);
    expect(container).toBeEmptyDOMElement();
  });

  it("is red in the last day only when it's the viewer's move", () => {
    const soon = deal({ expires_at: "2026-12-25T21:00:00" });
    const { unmount } = show(soon, undefined, true);
    expect(screen.getByText("9h left.")).toHaveClass("text-danger-text");
    unmount();
    show(soon, undefined, false);
    expect(screen.getByText("9h left.")).not.toHaveClass("text-danger-text");
  });
});
