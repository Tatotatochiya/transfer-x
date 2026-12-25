import { describe, expect, it } from "vitest";
import type { FairValueSignal, Player } from "../types/api";
import { askingPrice, listPrice } from "./playerPrice";

const player = (over: Partial<Player> = {}) => ({ market_value: null, ...over }) as Player;
const signal = (fair: number, gap?: { reference: number; pct: number }, confidence = "HIGH") =>
  ({ fair_value: fair, fair_value_low: fair, fair_value_high: fair, confidence,
     divergence: gap ? { reference_price: gap.reference, pct: gap.pct, band: "IN_LINE" } : null }) as unknown as FairValueSignal;
const price = (over: Partial<Parameters<typeof listPrice>[0]> = {}) =>
  listPrice({ freeAgent: false, asking: null, listedWithoutPrice: false, signal: undefined, viewer: "buyer", ...over });

describe("askingPrice", () => {
  it("is the listing's own price, else the server's reference, else the market value", () => {
    const s = signal(1, { reference: 2_000_000, pct: 0 });
    expect(askingPrice(player({ asking_price: 4_000_000, market_value: 3_000_000 }), s)).toBe(4_000_000);
    expect(askingPrice(player({ market_value: 3_000_000 }), s)).toBe(2_000_000);
    expect(askingPrice(player({ market_value: 3_000_000 }))).toBe(3_000_000);
    expect(askingPrice(player())).toBeNull();
  });
});

describe("listPrice", () => {
  it("an asking price leads, with the gap to the model in the viewer's colour", () => {
    const over = signal(12_000_000, { reference: 31_000_000, pct: 161 });
    expect(price({ asking: 31_000_000, signal: over })).toMatchObject({
      main: "£31M", unit: "asking", note: { text: "161% over model", colour: "text-warning-text" },
    });
    expect(price({ asking: 31_000_000, signal: over, viewer: "owner" }).note!.colour).toBe("text-success-text");
  });

  it("an asking price without a model value says so, but not before that's known", () => {
    expect(price({ asking: 31_000_000, signal: null }).note!.text).toBe("No model value");
    expect(price({ asking: 31_000_000 }).note).toBeNull();
  });

  it("listed without a price invites a buyer to offer; anyone else reads that he's open to offers", () => {
    expect(price({ listedWithoutPrice: true, signal: null })).toMatchObject({ main: "Make an offer", unit: null, note: { text: "No model value" } });
    expect(price({ listedWithoutPrice: true, signal: signal(9_000_000) }).note!.text).toBe("£9M model");
    expect(price({ listedWithoutPrice: true, viewer: "owner" }).main).toBe("Open to offers");
    expect(price({ listedWithoutPrice: true, viewer: "other" }).main).toBe("Open to offers");
  });

  it("falls back to the model, saying when its confidence is low", () => {
    expect(price({ signal: signal(44_000_000) })).toMatchObject({ main: "£44M", unit: "model", note: null });
    expect(price({ signal: signal(44_000_000, undefined, "LOW") }).note!.text).toBe("Low confidence");
  });

  it("knows nothing without either", () => {
    expect(price()).toMatchObject({ main: null, note: null });
    expect(price({ signal: null })).toMatchObject({ main: null, note: { text: "No model value" } });
  });

  it("a free agent costs nothing", () => {
    expect(price({ freeAgent: true, asking: 4_000_000, signal: signal(5_000_000) })).toEqual({ main: "Free", unit: null, note: null });
  });
});
