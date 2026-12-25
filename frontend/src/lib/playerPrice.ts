import type { FairValueSignal, Player } from "../types/api";
import { modelGap } from "./modelGap";
import { formatCompactCurrency, formatCurrency } from "./utils";

/**
 * The asking price a list shows for a player: his open listing's, else the
 * server's reference price (D7 excludes auctions), else the legacy
 * `market_value`. Null when there is none.
 */
export function askingPrice(
  player: Pick<Player, "market_value" | "asking_price">,
  signal?: FairValueSignal | null,
): number | null {
  return player.asking_price ?? signal?.divergence?.reference_price ?? player.market_value ?? null;
}

/** Whose player he is to the person looking: another club's, their own, or neither (agents, players, signed out). */
export type PriceViewer = "buyer" | "owner" | "other";

export interface ListPrice {
  /** "£31M", "Free", "Make an offer", or null when nothing is known. */
  main: string | null;
  unit: "asking" | "model" | null;
  /** The line under it: the gap to the model, or that there is no model value. */
  note: { text: string; colour: string } | null;
  /** The exact figures, for a hover. */
  title?: string;
}

const muted = (text: string) => ({ text, colour: "text-text-muted" });

/**
 * "What would he cost?" for a card or a row (app-refresh 7): nothing for a
 * free agent, else the asking price, else an invitation when he's listed
 * without one, else the model's value.
 *
 * `signal` is null when the model has no value for him, and undefined when
 * that isn't known: still loading, or not shown to this viewer.
 */
export function listPrice({ freeAgent, asking, listedWithoutPrice, signal, viewer }: {
  freeAgent: boolean;
  asking: number | null;
  listedWithoutPrice: boolean;
  signal: FairValueSignal | null | undefined;
  viewer: PriceViewer;
}): ListPrice {
  if (freeAgent) return { main: "Free", unit: null, note: null };

  const none = signal === null ? muted("No model value") : null;
  const title = signal
    ? `Model ${formatCurrency(signal.fair_value)}, ${signal.confidence?.toLowerCase()} confidence, range ${formatCompactCurrency(signal.fair_value_low)}–${formatCompactCurrency(signal.fair_value_high)}`
    : undefined;

  if (asking != null) {
    const gap = signal?.divergence && modelGap(signal.divergence.pct, viewer === "owner" ? "seller" : "buyer", signal.confidence);
    return { main: formatCompactCurrency(asking), unit: "asking", note: gap ? { text: gap.text, colour: gap.colour } : none, title };
  }
  const low = signal?.confidence === "LOW";
  if (listedWithoutPrice) {
    return {
      main: viewer === "buyer" ? "Make an offer" : "Open to offers",
      unit: null,
      note: signal ? muted(`${formatCompactCurrency(signal.fair_value)} model${low ? ", low confidence" : ""}`) : none,
      title,
    };
  }
  if (signal) return { main: formatCompactCurrency(signal.fair_value), unit: "model", note: low ? muted("Low confidence") : null, title };
  return { main: null, unit: null, note: none };
}
