import type { FairValueSignal, Offer } from "../../types/api";
import type { LiteOfferCard } from "../../hooks/useLite";
import { lastChange, offerRounds, type OfferRound } from "../../lib/offerChanges";
import { isLoan } from "../../lib/offerTerms";
import { formatCompactCurrency, formatCurrency, formatDate } from "../../lib/utils";
import { cap } from "./offerStatus";

interface Marker {
  key: string;
  label: string;
  value: number;
  dot: string;
  text: string;
  isCurrent?: boolean;
}

/**
 * The negotiation markers on the price spectrum: opening bid, current offer
 * (highlighted), confidential seller valuation (seller only), and latest ask.
 * The model valuation anchor is drawn separately above the track with its
 * shaded confidence band (`fair_value_low`–`fair_value_high`).
 */
export function standingMarkers(
  rounds: OfferRound[],
  side: "buyer" | "seller",
  valuation: number | null,
  modelValue: number | null = null,
): Marker[] {
  const theirs = rounds.filter((r) => r.side === "them" && r.fee != null);
  const mine = rounds.filter((r) => r.side === "me" && r.fee != null);
  const list: Marker[] = [];
  if (theirs.length) {
    list.push({ key: "first", label: side === "buyer" ? "Their 1st ask" : "Their 1st", value: theirs[0].fee!, dot: "h-3.5 w-3.5 bg-surface ring-2 ring-text-muted", text: "text-text-secondary" });
    list.push({ key: "theirs", label: side === "buyer" ? "Their ask" : "Current offer", value: theirs[theirs.length - 1].fee!,
      // The bid is the blue dot for both clubs; the seller's figure is the ask.
      dot: side === "buyer" ? "h-3.5 w-3.5 bg-surface ring-2 ring-warning-fill" : "h-4 w-4 bg-accent ring-4 ring-accent-bg",
      text: side === "buyer" ? "text-warning-text" : "text-accent", isCurrent: side === "seller" });
  }
  if (modelValue != null && modelValue > 0) {
    list.push({ key: "model", label: "Model", value: modelValue, dot: "h-3 w-3 bg-text ring-2 ring-surface", text: "text-text" });
  }
  if (side === "seller" && valuation != null) {
    list.push({ key: "valuation", label: "Your valuation", value: valuation, dot: "h-3.5 w-3.5 bg-surface ring-2 ring-text", text: "text-text" });
  }
  if (mine.length) {
    list.push({
      key: "mine",
      label: side === "seller" ? "Your ask" : "Your offer",
      value: mine[mine.length - 1].fee!,
      dot: side === "seller"
        ? "h-3.5 w-3.5 bg-surface ring-2 ring-warning-fill"
        : "h-4 w-4 bg-accent ring-4 ring-accent-bg",
      text: side === "seller" ? "text-warning-text" : "text-accent",
      isCurrent: side === "buyer",
    });
  }
  return list.filter((m, i) => !list.slice(i + 1).some((later) => later.value === m.value));
}

function Track({ markers, fairValue }: { markers: Marker[]; fairValue?: FairValueSignal | null }) {
  const modelMid = fairValue?.fair_value != null && Number(fairValue.fair_value) > 0 ? Number(fairValue.fair_value) : null;
  const modelLow = fairValue?.fair_value_low != null && Number(fairValue.fair_value_low) > 0 ? Number(fairValue.fair_value_low) : null;
  const modelHigh = fairValue?.fair_value_high != null && Number(fairValue.fair_value_high) > 0 ? Number(fairValue.fair_value_high) : null;

  const trackMarkers = modelMid != null ? markers.filter((m) => m.key !== "model") : markers;
  const bounds: number[] = trackMarkers.map((m) => m.value);
  if (modelMid != null) bounds.push(modelMid);
  if (modelLow != null) bounds.push(modelLow);
  if (modelHigh != null) bounds.push(modelHigh);

  const rawMin = Math.min(...bounds);
  const rawMax = Math.max(...bounds);
  const span = Math.max(rawMax - rawMin, 1);
  const pad = span * 0.08;
  const min = rawMin - pad;
  const max = rawMax + pad;
  const pos = (v: number) => Math.max(0, Math.min(100, ((v - min) / (max - min)) * 100));

  const sorted = [...trackMarkers].sort((a, b) => a.value - b.value);
  const first = trackMarkers.find((m) => m.key === "first");
  const current = trackMarkers.find((m) => m.key === "theirs") ?? trackMarkers.find((m) => m.key === "mine");
  const ask = trackMarkers.find((m) => m.key === "mine") ?? trackMarkers.find((m) => m.key === "valuation");
  const gap = current && ask && current.value !== ask.value ? Math.abs(ask.value - current.value) : null;

  const label = [
    ...trackMarkers.map((m) => `${m.label} ${formatCurrency(m.value)}.`),
    modelMid != null ? `Model ${formatCurrency(modelMid)}.` : "",
    gap != null ? `Gap ${formatCurrency(gap)}.` : "",
  ].filter(Boolean).join(" ");

  return (
    <div role="img" aria-label={label} className="relative mx-2 h-[112px]">
      {/* Model anchor chip + dashed vertical line (edge-safe on narrow viewports) */}
      {modelMid != null && (() => {
        const mp = pos(modelMid);
        const chipAlign = mp < 18 ? "left-0" : mp > 82 ? "right-0" : "-translate-x-1/2";
        const chipStyle = mp < 18 || mp > 82 ? undefined : { left: `${mp}%` };
        return (
          <div aria-hidden>
            <span
              className={`absolute top-0 z-10 rounded bg-text px-2 py-0.5 text-caption font-bold text-surface tabular-nums whitespace-nowrap ${chipAlign}`}
              style={chipStyle}
            >
              Model {formatCompactCurrency(modelMid)}
            </span>
            <span
              className="absolute top-[26px] z-0 h-6 w-px -translate-x-1/2 border-l border-dashed border-text-muted"
              style={{ left: `${mp}%` }}
            />
          </div>
        );
      })()}

      {/* Base track */}
      <div className="absolute inset-x-0 top-[50px] h-2 rounded-full bg-border-quiet" />

      {/* Shaded model confidence band */}
      {modelLow != null && modelHigh != null && modelHigh > modelLow && (
        <div
          aria-hidden
          className="absolute top-[50px] h-2 rounded-full bg-accent-bg-strong"
          style={{
            left: `${pos(modelLow)}%`,
            width: `${Math.max(2, pos(modelHigh) - pos(modelLow))}%`,
          }}
        />
      )}

      {/* Bid progression fill between opening bid and current bid */}
      {first && current && first.value !== current.value && (
        <div
          aria-hidden
          className="absolute top-[50px] h-2 rounded-full bg-accent"
          style={{
            left: `${Math.min(pos(first.value), pos(current.value))}%`,
            width: `${Math.max(2, Math.abs(pos(current.value) - pos(first.value)))}%`,
          }}
        />
      )}

      {/* Negotiation marker dots + labels */}
      {sorted.map((m, i) => {
        const p = pos(m.value);
        const end = i === 0 && p < 18 ? "left" : i === sorted.length - 1 && p > 82 ? "right" : null;
        const align = end === "left" ? "text-left" : end === "right" ? "text-right" : "-translate-x-1/2 text-center";
        const dotTop = m.isCurrent ? "top-[46px]" : "top-[47px]";
        return (
          <div key={m.key} aria-hidden>
            <span
              className={`absolute ${dotTop} z-10 -translate-x-1/2 rounded-full ${m.dot}`}
              style={{ left: `${p}%` }}
            />
            <span
              className={`absolute top-[68px] whitespace-nowrap ${align}`}
              style={end ? { [end]: 0 } : { left: `${p}%` }}
            >
              <span className={`block text-caption font-bold leading-tight tabular-nums ${m.text}`}>
                {formatCompactCurrency(m.value)}
              </span>
              <span className="block text-caption leading-tight text-text-muted">{m.label}</span>
            </span>
          </div>
        );
      })}
    </div>
  );
}

const VERB: Record<OfferRound["kind"], string> = { SENT: "offered", COUNTERED: "countered", IMPROVED: "raised" };

export function RoundsList({ offer, rounds, other }: { offer: Offer; rounds: OfferRound[]; other: string }) {
  const change = lastChange(offer);
  const summary = change?.changes.map((c) => `${c.label} ${c.was} → ${c.now}`).join(" · ");
  const who = (r: OfferRound) => r.side === "me" ? "You" : r.side === "them" ? cap(other)
    : r.side === "buyer" ? "The buying club" : "The selling club";
  return (
    <ol className="divide-y divide-rule">
      {[...rounds].reverse().map((r, i) => (
        <li key={`${r.at}-${i}`} className="flex items-start justify-between gap-3 py-2.5">
          <div className="min-w-0">
            <p className="text-body font-semibold text-text">{who(r)} {VERB[r.kind]}</p>
            <p className="text-small text-text-muted">{formatDate(r.at)}</p>
            {i === 0 && r.kind !== "SENT" && summary && <p className="mt-0.5 text-body text-text-secondary">{summary}</p>}
          </div>
          {r.fee != null && !isLoan(offer) && <p className="shrink-0 text-body font-bold text-text tabular-nums">{formatCurrency(r.fee)}</p>}
        </li>
      ))}
    </ol>
  );
}

/**
 * "Where it stands": proportional negotiation spectrum with shaded model
 * confidence range, high-contrast model anchor pill, blue bid progression fill,
 * and side-aware spread badge.
 */
export default function OfferStanding({
  offer,
  myClubId,
  side,
  other,
  card,
  fairValue = null,
  modelValue = null,
  desktop,
  roundsOpen,
  onToggleRounds,
  onShowHistory,
}: {
  offer: Offer;
  myClubId: string | undefined;
  side: "buyer" | "seller" | null;
  other: string;
  card?: LiteOfferCard;
  fairValue?: FairValueSignal | null;
  modelValue?: number | null;
  desktop: boolean;
  roundsOpen: boolean;
  onToggleRounds: () => void;
  onShowHistory: () => void;
}) {
  const rounds = offerRounds(offer, myClubId);
  if (rounds.length < 2) return null;

  const fvNum = fairValue?.fair_value != null ? Number(fairValue.fair_value) : modelValue;
  const markers = side && !isLoan(offer)
    ? standingMarkers(rounds, side, side === "seller" ? card?.your_valuation ?? null : null, fvNum)
    : [];
  const hasTrack = markers.length >= 2 && new Set(markers.map((m) => m.value)).size >= 2;
  const feeNum = offer.fee_amount != null ? Number(offer.fee_amount) : null;
  const spreadPct = !isLoan(offer) && feeNum != null && feeNum > 0 && fvNum != null && fvNum > 0
    ? ((feeNum - fvNum) / fvNum) * 100
    : null;
  const spreadCls = spreadPct == null
    ? ""
    : side === "seller"
      ? (spreadPct >= 0 ? "bg-success-bg text-success-text ring-1 ring-success-ring" : spreadPct < -10 ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring" : "bg-surface-inset text-text-secondary ring-1 ring-border")
      : (spreadPct <= 0 ? "bg-success-bg text-success-text ring-1 ring-success-ring" : spreadPct > 10 ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring" : "bg-surface-inset text-text-secondary ring-1 ring-border");
  const rangeText = fairValue?.fair_value_low != null && fairValue?.fair_value_high != null && Number(fairValue.fair_value_high) > Number(fairValue.fair_value_low)
    ? `Model range ${formatCompactCurrency(Number(fairValue.fair_value_low))}–${formatCompactCurrency(Number(fairValue.fair_value_high))}`
    : null;
  const n = rounds.length;

  return (
    <section aria-label="Where it stands" className="rounded-xl bg-surface px-4 py-4 ring-1 ring-border shadow-[0_1px_2px_rgba(16,24,40,0.05)]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
          <p className="text-body font-bold text-text">Where it stands</p>
          <p className="text-small text-text-muted">
            Round {n}
            {desktop && (
              <>
                {" · "}
                <button type="button" onClick={onShowHistory} className="font-semibold text-accent hover:underline">
                  all rounds
                </button>
              </>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {spreadPct != null && (
            <span className={`rounded-md px-2 py-0.5 text-caption font-semibold tabular-nums ${spreadCls}`}>
              {spreadPct >= 0 ? "+" : "−"}{Math.abs(spreadPct).toFixed(1)}% vs model
            </span>
          )}
          {rangeText && <span className="text-caption text-text-muted tabular-nums">{rangeText}</span>}
        </div>
      </div>

      {hasTrack && (
        <div className="mt-3">
          <Track markers={markers} fairValue={fairValue} />
        </div>
      )}

      {!desktop && (
        <>
          <button
            type="button"
            aria-expanded={roundsOpen}
            aria-controls="offer-rounds"
            onClick={onToggleRounds}
            className="min-h-11 text-body font-semibold text-accent"
          >
            {roundsOpen ? "Hide rounds" : `Show all ${n} round${n === 1 ? "" : "s"}`}
          </button>
          {roundsOpen && <div id="offer-rounds"><RoundsList offer={offer} rounds={rounds} other={other} /></div>}
        </>
      )}
    </section>
  );
}
