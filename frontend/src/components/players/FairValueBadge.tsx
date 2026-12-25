import type { FairValueSignal } from "../../types/api";
import { modelGap } from "../../lib/modelGap";
import { formatCompact, formatDate } from "../../lib/utils";
import ValuationBreakdownPopover from "./ValuationBreakdownPopover";

interface Props {
  signal: FairValueSignal | null | undefined;
  /** Label for the reference price in the full strip (e.g. "Agreed fee"). */
  referenceLabel?: string;
  /** Card form: the model and the gap only, with no breakdown. */
  compact?: boolean;
  /** Whose side the gap's colour is from: under the model is good for a buyer, over it for a seller. */
  side?: "buyer" | "seller";
}

const money = (value: number) => formatCompact(Number(value));

function isStale(asOf: string): boolean {
  return Date.now() - new Date(asOf).getTime() > 60 * 86_400_000;
}

/** A price against the model's value (TRA-92, app-refresh 3.7): plain words,
 *  always "model", never a verdict. The range, the confidence and the date are
 *  in the breakdown. Renders nothing without a signal. */
export default function FairValueBadge({ signal, referenceLabel, compact = false, side = "buyer" }: Props) {
  if (!signal) return null;

  const low = signal.confidence === "LOW";
  const divergence = signal.divergence;
  const gap = divergence ? modelGap(divergence.pct, side, signal.confidence) : null;
  const model = `Model ${money(signal.fair_value)}`;

  if (compact) {
    return (
      <span
        className={`text-caption font-semibold tabular-nums ${low ? "text-text-muted" : "text-text-secondary"}`}
        title={`Range ${money(signal.fair_value_low)}–${money(signal.fair_value_high)}, ${signal.confidence.toLowerCase()} confidence`}
      >
        {model}
        {gap ? <> · <span className={gap.colour}>{gap.short}</span></> : low ? ", low confidence" : null}
      </span>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-caption tabular-nums">
      {divergence && (
        <>
          <span className="text-text-secondary">{referenceLabel ?? "Asking"} {money(divergence.reference_price)}</span>
          <span aria-hidden className="text-text-muted">·</span>
        </>
      )}
      <span className={`font-semibold ${low ? "text-text-muted" : "text-text-secondary"}`}>{model}</span>
      {gap && (
        <>
          <span aria-hidden className="text-text-muted">·</span>
          <span className={`font-semibold ${gap.colour}`}>{gap.text}</span>
        </>
      )}
      {!gap && low && <span className="text-text-muted">low confidence</span>}
      {isStale(signal.as_of) && (
        <span className="text-warning-text-alt">as of {formatDate(signal.as_of)}</span>
      )}
      <ValuationBreakdownPopover signal={signal} />
    </div>
  );
}
