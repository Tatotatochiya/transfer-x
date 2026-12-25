import { useEffect, useRef, useState } from "react";
import type { FairValueSignal, ValuationDriver } from "../../types/api";
import { formatCompact, formatCurrency, formatDate } from "../../lib/utils";

/** market-v3 value build-up: each factor and where it takes the number.
 *  Neutral steps (×1.00) are hidden to keep the popover short. */
function DriverRows({ drivers }: { drivers: ValuationDriver[] }) {
  const shown = drivers.filter((d) => d.factor == null || Math.abs(d.factor - 1) >= 0.005);
  return (
    <div className="space-y-1.5">
      {shown.map((d) => (
        <div key={d.key} className="flex items-center justify-between gap-2 text-caption" title={d.detail}>
          <span className="text-text-muted truncate">{d.label}</span>
          <span className="shrink-0 tabular-nums text-text-secondary">
            {d.factor != null && (
              <span className={d.factor >= 1 ? "text-text-secondary" : "text-text-muted"}>
                ×{d.factor.toFixed(2)}{" "}
              </span>
            )}
            <span className="font-semibold">{formatCurrency(d.value_after)}</span>
          </span>
        </div>
      ))}
    </div>
  );
}

function ageLine(signal: FairValueSignal): string {
  const factor = Number(signal.age_factor).toFixed(2);
  if (signal.age == null) return `Age unknown — factor ×${factor}`;
  const age = signal.age;
  const phase =
    age <= 20 ? "development years"
    : age <= 23 ? "approaching peak"
    : age <= 27 ? "peak years"
    : age <= 30 ? "post-peak"
    : "veteran decline";
  return `Age ${age} — ${phase} (×${factor})`;
}

function confidenceLine(signal: FairValueSignal): string {
  const minutes = signal.minutes != null ? `${signal.minutes.toLocaleString("en-GB")} minutes this season` : "limited data";
  return `${signal.confidence} confidence — ${minutes}`;
}

/** Info trigger + popover explaining the model number (TRA-92).
 *  The footer disclaimer is mandatory (D5) — never remove it. */
export default function ValuationBreakdownPopover({ signal }: { signal: FairValueSignal }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onClickOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, [open]);

  const topDrivers = signal.breakdown.slice(0, 5);
  const valueDrivers = signal.drivers ?? [];

  return (
    <div ref={ref} className="relative inline-flex">
      <button
        onClick={(e) => { e.stopPropagation(); setOpen((o) => !o); }}
        title="How this estimate is built"
        aria-label="Valuation breakdown"
        className="rounded p-0.5 text-text-muted hover:text-text-secondary transition-colors"
      >
        <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      </button>

      {open && (
        <div className="absolute right-0 top-6 z-50 w-72 rounded-xl bg-surface p-4 shadow-xl ring-1 ring-border">
          {valueDrivers.length > 0 && (
            <>
              <p className="mb-2 text-caption font-semibold text-text-secondary">
                How the value builds
              </p>
              <DriverRows drivers={valueDrivers} />
              {signal.fee_anchor && !signal.fee_anchor.applied && signal.last_transfer && (
                <p className="mt-1.5 text-small text-text-muted">
                  Last fee not used: {signal.fee_anchor.reason}
                </p>
              )}
              {signal.comparables_used != null && signal.comparables_used > 0 && (
                <p className="mt-1.5 text-small text-text-muted">
                  Checked against {signal.comparables_used} comparable transfers
                </p>
              )}
              <div className="my-3 border-t border-rule" />
            </>
          )}
          <p className="mb-2 text-caption font-semibold text-text-secondary">
            {valueDrivers.length > 0 ? "Performance score drivers" : "Top drivers"}
          </p>
          <div className="space-y-1.5">
            {topDrivers.map((row) => (
              <div key={row.label} className="flex items-center justify-between gap-2 text-caption">
                <span className="text-text-muted truncate">{row.label}</span>
                <span className="shrink-0 tabular-nums text-text-secondary">
                  {row.value} <span className="text-text-muted">·</span>{" "}
                  <span className="font-semibold">{Number(row.contribution).toFixed(1)}</span>
                </span>
              </div>
            ))}
          </div>

          <div className="mt-3 space-y-1 border-t border-rule pt-2.5 text-small text-text-muted">
            <p>{ageLine(signal)}</p>
            <p>League tier {signal.league_tier}</p>
            <p>Range {formatCompact(Number(signal.fair_value_low))}–{formatCompact(Number(signal.fair_value_high))}</p>
            <p>{confidenceLine(signal)}</p>
          </div>

          <p className="mt-3 border-t border-rule pt-2.5 text-small leading-relaxed text-text-muted">
            Model {signal.model_version} · as of {formatDate(signal.as_of)} ·{" "}
            Model estimate — not an official valuation.
          </p>
        </div>
      )}
    </div>
  );
}
