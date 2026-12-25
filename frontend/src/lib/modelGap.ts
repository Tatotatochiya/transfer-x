import type { ValuationConfidence } from "../types/enums";

/**
 * A price against the model's value (app-refresh 3.7): "5.7% over model".
 * Green when it's 2% or more in the viewer's favour (under for a buyer, over
 * for a seller), amber when it's 2% or more against them, plain text between.
 * Never red. A low-confidence figure stays muted, and says so.
 */
export function modelGap(pct: number, side: "buyer" | "seller", confidence?: ValuationConfidence | null): {
  text: string;
  /** For beside the model's own figure: "5.7% over". */
  short: string;
  colour: string;
} {
  const p = Math.round(Number(pct) * 10) / 10;
  const low = confidence === "LOW" ? ", low confidence" : "";
  const amount = `${Math.abs(p)}% ${p > 0 ? "over" : "under"}`;
  const favour = side === "seller" ? p : -p;
  return {
    text: (p === 0 ? "Same as model" : `${amount} model`) + low,
    short: (p === 0 ? "the same" : amount) + low,
    colour: low ? "text-text-muted" : favour >= 2 ? "text-success-text" : favour <= -2 ? "text-warning-text" : "text-text",
  };
}
