import type { FairValueSignal } from "../../types/api";
import type { ValuationBand } from "../../types/enums";
import { formatCompact, formatDate } from "../../lib/utils";
import ValuationBreakdownPopover from "./ValuationBreakdownPopover";

interface Props {
  signal: FairValueSignal | null | undefined;
  /** Label for the reference price in the full strip (e.g. "Agreed fee"). */
  referenceLabel?: string;
  /** Card form: a single pill instead of the full strip. */
  compact?: boolean;
  /** Perspective for colour coding: below model is green for a buyer, above model is green for a seller. */
  side?: "buyer" | "seller";
}

// D5 copy rules: only these phrases, always "model" — never a verdict.
export const BAND_PHRASE: Record<ValuationBand, string> = {
  WELL_BELOW: "Well below model",
  BELOW: "Below model",
  IN_LINE: "In line with model",
  ABOVE: "Above model",
  WELL_ABOVE: "Well above model",
};

export const BAND_COLOUR: Record<ValuationBand, string> = {
  WELL_BELOW: "text-success-text",
  BELOW: "text-success-text-alt",
  IN_LINE: "text-text-muted",
  ABOVE: "text-warning-text",
  WELL_ABOVE: "text-danger-text",
};

export const SELLER_BAND_COLOUR: Record<ValuationBand, string> = {
  WELL_BELOW: "text-danger-text",
  BELOW: "text-warning-text",
  IN_LINE: "text-text-muted",
  ABOVE: "text-success-text-alt",
  WELL_ABOVE: "text-success-text",
};

function compactMoney(value: number): string {
  return formatCompact(Number(value));
}

function signedPct(pct: number): string {
  const rounded = Math.round(Number(pct));
  return `${rounded >= 0 ? "+" : "−"}${Math.abs(rounded)}%`;
}

function isStale(asOf: string): boolean {
  return Date.now() - new Date(asOf).getTime() > 60 * 86_400_000;
}

/** The fair-value signal (TRA-92). Renders nothing when `signal` is absent —
 *  never a placeholder value. */
export default function FairValueBadge({ signal, referenceLabel, compact = false, side = "buyer" }: Props) {
  if (!signal) return null;

  const low = signal.confidence === "LOW";
  const divergence = signal.divergence;
  const palette = side === "seller" ? SELLER_BAND_COLOUR : BAND_COLOUR;
  const bandColour = divergence ? palette[divergence.band] : "text-text-muted";

  if (compact) {
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-caption font-semibold tabular-nums ring-1 ${
          low
            ? "bg-surface-inset text-text-muted ring-border"
            : "bg-surface-inset text-text-secondary ring-input-border"
        }`}
        title={`Model fair value ${compactMoney(signal.fair_value)} (${signal.confidence} confidence)`}
      >
        Model {compactMoney(signal.fair_value)}
        {divergence && (
          <span className={low ? "text-text-muted" : bandColour}>
            · {signedPct(divergence.pct)}
          </span>
        )}
      </span>
    );
  }

  return (
    <div
      className={`flex flex-wrap items-center gap-x-2 gap-y-1 text-caption tabular-nums ${
        low ? "opacity-70" : ""
      }`}
    >
      {divergence && (
        <>
          <span className="text-text-secondary">
            {referenceLabel ?? "Asking"} {compactMoney(divergence.reference_price)}
          </span>
          <span className="text-text-muted">·</span>
        </>
      )}
      <span className="font-semibold text-text-secondary">Model {compactMoney(signal.fair_value)}</span>
      <span className="text-text-muted">
        (range {compactMoney(signal.fair_value_low)}–{compactMoney(signal.fair_value_high)})
      </span>
      {divergence && (
        <>
          <span className="text-text-muted">·</span>
          <span className={`font-semibold ${low ? "text-text-muted" : bandColour}`}>
            {signedPct(divergence.pct)} {BAND_PHRASE[divergence.band].toLowerCase()}
          </span>
        </>
      )}
      <span
        className={`rounded-full px-1.5 py-0.5 text-caption font-semibold ring-1 ${
          low
            ? "bg-surface-inset text-text-muted ring-border"
            : "bg-surface-inset text-text-muted ring-input-border"
        }`}
      >
        {low ? "Low confidence" : `${signal.confidence} confidence`}
      </span>
      {isStale(signal.as_of) && (
        <span className="text-warning-text-alt">as of {formatDate(signal.as_of)}</span>
      )}
      <ValuationBreakdownPopover signal={signal} />
    </div>
  );
}
