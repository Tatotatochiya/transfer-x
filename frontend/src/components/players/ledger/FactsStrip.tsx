import { useState, type ReactNode } from "react";

import { formText } from "../../../lib/form";
import { parseValuation } from "../../../lib/money";
import { formatCompactIn, formatCurrency } from "../../../lib/utils";
import type { FairValueSignal, LastTransfer, PlayerDetail, PlayerLedger } from "../../../types/api";

/**
 * The player profile 3-module hero band + secondary facts strip:
 * - Module 1: Model valuation card with low–mid–high spectrum bar + active bid pin + inline own-club valuation edit
 * - Module 2: Contract urgency pill + Form score with 5-bar CSS momentum visual
 * - Module 3 (`heroSlot`): Promoted AI Squad Fit card for club viewers
 * Populated optional facts (Last transfer, Market value, Wage, Release clause)
 * render cleanly below; unknown/empty optional facts collapse into one muted line.
 */

const money = (raw: number | string | null | undefined, currency?: string | null) => {
  if (raw == null || raw === "" || Number.isNaN(Number(raw))) return "—";
  const v = Number(raw);
  const sym = currency === "EUR" ? "€" : currency === "USD" ? "$" : "£";
  return formatCompactIn(sym, v);
};
export const monthYear = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { month: "short", year: "numeric" });

export function monthsRemaining(iso: string): number {
  const end = new Date(iso);
  const now = new Date();
  return (end.getFullYear() - now.getFullYear()) * 12 + end.getMonth() - now.getMonth();
}

export function timeLeft(months: number): string {
  if (months <= 0) return "Ending";
  const years = Math.floor(months / 12);
  const rem = months % 12;
  return [years ? `${years} yr` : "", rem ? `${rem} mo` : ""].filter(Boolean).join(" ") + " left";
}

function Cell({ label, value, sub, valueClass = "text-text" }: { label: string; value: ReactNode; sub?: ReactNode; valueClass?: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5 px-3.5 py-2.5 shadow-[-1px_0_0_var(--color-rule-faint)]">
      <span className="text-caption font-semibold text-text-secondary">{label}</span>
      <span className={`truncate text-body font-bold tabular-nums ${valueClass}`}>{value}</span>
      {sub != null && <span className="truncate text-small text-text-muted">{sub}</span>}
    </div>
  );
}

const SOURCE: Record<string, string> = { TRANSFERMARKT: "Transfermarkt", ETV: "Estimated", MANUAL: "Club", CAPOLOGY: "Capology" };

function FormBars({ score }: { score: number | null }) {
  if (score == null) return null;
  const filledCount = score >= 80 ? 5 : score >= 65 ? 4 : score >= 50 ? 3 : score >= 35 ? 2 : 1;
  const heights = ["h-2", "h-3", "h-3.5", "h-4.5", "h-6"];
  return (
    <div className="mt-2 flex h-6 items-end gap-1.5" aria-hidden="true">
      {heights.map((h, i) => {
        const active = i < filledCount;
        const color = !active
          ? "bg-border-quiet"
          : i === 4 && score >= 65
          ? "bg-success"
          : i >= 2
          ? "bg-accent"
          : "bg-accent-soft";
        return <span key={i} className={`w-2.5 rounded-sm ${h} ${color}`} />;
      })}
    </div>
  );
}

export default function FactsStrip({
  player,
  fairValue,
  form,
  isMyPlayer,
  valuationPending,
  onSaveValuation,
  lastTransfer,
  lastMove = null,
  myOffer = null,
  heroSlot = null,
}: {
  lastTransfer?: LastTransfer | null;
  /** He has moved on TransferEx since; `lastTransfer` is then the older fee. */
  lastMove?: PlayerLedger["last_move"];
  player: PlayerDetail;
  fairValue: FairValueSignal | null;
  form: { score: number | null; trend: number | null };
  isMyPlayer: boolean;
  valuationPending: boolean;
  onSaveValuation: (value: number | null) => void;
  myOffer?: { id: string; feeAmount: number | null; isLoan: boolean } | null;
  heroSlot?: ReactNode;
}) {
  const contract = player.active_contract;
  const end = contract?.end_date ?? player.contract_expiry ?? null;
  const monthsLeft = end ? monthsRemaining(end) : null;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");

  const ownWage = isMyPlayer && contract?.wage_weekly != null;
  const wage = ownWage ? contract!.wage_weekly : player.wage_weekly;
  const wageSub = ownWage ? "Contract" : player.wage_weekly != null
    ? `${SOURCE[player.wage_source ?? ""] ?? "Estimate"} est.` : "No public estimate";

  const save = () => {
    const value = parseValuation(draft);
    if (value === undefined) return;
    onSaveValuation(value);
    setEditing(false);
  };

  // Valuation spectrum bounds (including optional active permanent offer pin).
  const fvMid = fairValue?.fair_value != null ? Number(fairValue.fair_value) : null;
  const fvLow = fairValue?.fair_value_low != null ? Number(fairValue.fair_value_low) : null;
  const fvHigh = fairValue?.fair_value_high != null ? Number(fairValue.fair_value_high) : null;
  const bid = myOffer && !myOffer.isLoan && myOffer.feeAmount != null && myOffer.feeAmount > 0 ? myOffer.feeAmount : null;
  const showSpectrum = !!fairValue && !fairValue.free_transfer_likely && fvLow != null && fvHigh != null && fvHigh > fvLow && fvMid != null;
  const spreadPct = bid != null && fvMid != null && fvMid > 0 ? ((bid - fvMid) / fvMid) * 100 : null;

  let specMin = fvLow ?? 0;
  let specMax = fvHigh ?? 1;
  if (bid != null) {
    specMin = Math.min(specMin, bid);
    specMax = Math.max(specMax, bid);
  }
  const specSpan = Math.max(specMax - specMin, 1);
  const specPos = (v: number) => Math.max(3, Math.min(97, ((v - specMin) / specSpan) * 100));
  const bidPos = bid != null ? specPos(bid) : null;
  const bidLabelPos: React.CSSProperties =
    bidPos == null
      ? {}
      : bidPos < 22
      ? { left: 0 }
      : bidPos > 78
      ? { right: 0 }
      : { left: `${bidPos}%` };
  const bidLabelAlign =
    bidPos == null ? "" : bidPos < 22 ? "text-left" : bidPos > 78 ? "text-right" : "-translate-x-1/2 text-center";

  const urgencyCls = monthsLeft == null
    ? ""
    : monthsLeft <= 6
    ? "bg-danger-bg text-danger-text ring-1 ring-danger-ring"
    : monthsLeft <= 12
    ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring"
    : "bg-surface-inset text-text-secondary ring-1 ring-border";

  const urgencyText = monthsLeft == null
    ? null
    : monthsLeft <= 0
    ? "Ending"
    : monthsLeft <= 6
    ? `${timeLeft(monthsLeft)} · Expiring`
    : monthsLeft <= 12
    ? `${timeLeft(monthsLeft)} · Leverage`
    : timeLeft(monthsLeft);

  // Secondary populated facts vs collapsed missing metadata line.
  const hasSecondary = !!lastTransfer || !!lastMove || player.market_value != null || wage != null || (!isMyPlayer && contract?.release_clause != null);
  const missing: string[] = [];
  if (!lastTransfer) missing.push(lastMove ? "Last fee: None on record" : "Last transfer: No fee on record");
  if (player.market_value == null) missing.push("Market value: Not on record");
  if (wage == null) missing.push("Wage: Not public");
  if (!isMyPlayer && contract?.release_clause == null) missing.push("Release clause: None on record");

  return (
    <div className="space-y-2.5">
      {/* 3-module hero band */}
      <div className={`grid grid-cols-1 gap-3 ${heroSlot ? "lg:grid-cols-3" : "lg:grid-cols-2"}`}>
        {/* Module 1: Model valuation + range spectrum + own-club valuation */}
        <div className="min-w-0 flex flex-col justify-between rounded-xl bg-surface p-4 ring-1 ring-border shadow-[0_1px_2px_rgba(16,24,40,0.05)]">
          <div>
            <span className="text-caption font-semibold text-text-secondary">Model value</span>
            <div className="mt-1 flex flex-wrap items-baseline gap-2">
              <span className="text-title font-bold tabular-nums text-text">
                {fairValue ? money(fairValue.fair_value) : "—"}
              </span>
              {fairValue?.free_transfer_likely && (
                <span className="rounded-full bg-surface-inset px-2 py-0.5 text-caption font-semibold text-text-secondary ring-1 ring-border">
                  Free transfer likely
                </span>
              )}
              {!fairValue && (
                <span className="text-caption text-text-muted">Not enough recent data</span>
              )}
              {spreadPct != null && (
                <span
                  className={`rounded-md px-2 py-0.5 text-caption font-semibold tabular-nums ${
                    spreadPct > 10
                      ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring"
                      : spreadPct <= 0
                      ? "bg-success-bg text-success-text ring-1 ring-success-ring"
                      : "bg-surface-inset text-text-secondary ring-1 ring-border"
                  }`}
                >
                  Your offer {spreadPct >= 0 ? "+" : "−"}{Math.abs(spreadPct).toFixed(1)}%
                </span>
              )}
            </div>

            {isMyPlayer && (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-caption">
                <span className="text-text-muted">Yours:</span>
                {editing ? (
                  <form className="flex items-center gap-1" onSubmit={(e) => { e.preventDefault(); save(); }}>
                    <input
                      autoFocus
                      aria-label="Club valuation in millions of pounds"
                      value={draft}
                      onChange={(e) => setDraft(e.target.value)}
                      onKeyDown={(e) => { if (e.key === "Escape") setEditing(false); }}
                      placeholder="e.g. 22m"
                      className="w-20 rounded-md bg-surface-inset px-2 py-0.5 text-input lg:text-body tabular-nums text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
                    />
                    <span className="text-small text-text-muted">m</span>
                    <button type="submit" disabled={valuationPending} className="text-small font-semibold text-accent">Save</button>
                  </form>
                ) : (
                  <button
                    type="button"
                    onClick={() => {
                      setDraft(contract?.club_valuation != null ? String(+(contract.club_valuation / 1e6).toFixed(2)) : "");
                      setEditing(true);
                    }}
                    disabled={!contract}
                    title={contract ? "Edit your valuation" : "Record his contract first"}
                    className={
                      contract?.club_valuation != null
                        ? "font-bold tabular-nums text-text hover:text-accent disabled:cursor-default disabled:hover:text-text"
                        : "rounded-md bg-accent-bg px-2 py-0.5 text-caption font-semibold text-accent ring-1 ring-accent-ring hover:bg-accent-bg-strong disabled:cursor-not-allowed disabled:opacity-60"
                    }
                  >
                    {contract?.club_valuation != null
                      ? <>{formatCurrency(contract.club_valuation)} <span aria-hidden="true">✎</span></>
                      : "Set valuation"}
                  </button>
                )}
              </div>
            )}
          </div>

          {showSpectrum && fvLow != null && fvHigh != null && fvMid != null && (
            <div className={bid != null ? "mt-8" : "mt-5"}>
              <div className="relative h-2.5 rounded-full bg-surface-inset ring-1 ring-border">
                <div
                  className="absolute inset-y-0 rounded-full bg-accent-bg-strong"
                  style={{
                    left: `${specPos(fvLow)}%`,
                    width: `${Math.max(4, specPos(fvHigh) - specPos(fvLow))}%`,
                  }}
                />
                <span
                  aria-hidden="true"
                  title={`Model ${money(fvMid)}`}
                  className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-text ring-2 ring-surface"
                  style={{ left: `${specPos(fvMid)}%` }}
                />
                {bid != null && bidPos != null && (
                  <>
                    <span
                      aria-hidden="true"
                      className={`absolute -top-6 whitespace-nowrap text-caption font-bold text-accent tabular-nums ${bidLabelAlign}`}
                      style={bidLabelPos}
                    >
                      Bid {money(bid)}
                    </span>
                    <span
                      aria-hidden="true"
                      title={`Your offer ${money(bid)}`}
                      className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent ring-2 ring-surface"
                      style={{ left: `${bidPos}%` }}
                    />
                  </>
                )}
              </div>
              <div className="mt-1.5 flex flex-wrap justify-between gap-x-2 gap-y-0.5 text-caption text-text-muted tabular-nums">
                <span>{money(fvLow)} low</span>
                <span>{money(fvMid)} mid</span>
                <span>{money(fvHigh)} high</span>
              </div>
            </div>
          )}
        </div>

        {/* Module 2: Contract urgency + Form momentum visual */}
        <div className="min-w-0 grid grid-cols-2 gap-3 rounded-xl bg-surface p-4 ring-1 ring-border shadow-[0_1px_2px_rgba(16,24,40,0.05)]">
          <div className="min-w-0 flex flex-col justify-between border-r border-rule-faint pr-3">
            <span className="text-caption font-semibold text-text-secondary">Contract</span>
            <div className="mt-2">
              <p className="text-headline font-bold tabular-nums text-text">{end ? monthYear(end) : "—"}</p>
              {urgencyText && (
                <span className={`mt-1.5 inline-block rounded-full px-2 py-0.5 text-caption font-semibold ${urgencyCls}`}>
                  {urgencyText}
                </span>
              )}
              {isMyPlayer && contract?.start_date && (
                <p className="mt-1 text-caption text-text-muted">Started {monthYear(contract.start_date)}</p>
              )}
            </div>
          </div>

          <div className="min-w-0 flex flex-col justify-between pl-1">
            <span className="text-caption font-semibold text-text-secondary">Form (last 5)</span>
            <div className="mt-2">
              <div className="flex items-baseline gap-1.5 tabular-nums">
                <span className={`text-title font-bold ${form.score == null ? "text-text" : formText(form.score)}`}>
                  {form.score == null ? "—" : Math.round(form.score)}
                </span>
                {form.trend != null && form.trend !== 0 && (
                  <span
                    aria-label={form.trend > 0 ? "rising" : "falling"}
                    className={`text-caption font-bold ${form.trend > 0 ? "text-success-text" : "text-danger-text"}`}
                  >
                    {form.trend > 0 ? `▲ +${Math.round(form.trend)}` : `▼ ${Math.round(form.trend)}`}
                  </span>
                )}
              </div>
              <FormBars score={form.score} />
            </div>
          </div>
        </div>

        {/* Module 3: Promoted AI Squad Fit slot (club viewers) */}
        {heroSlot}
      </div>

      {/* Populated secondary facts strip */}
      {hasSecondary && (
        <div className="grid grid-cols-[repeat(auto-fit,minmax(160px,1fr))] overflow-hidden rounded-[10px] bg-surface ring-1 ring-border">
          {lastMove && (
            <Cell
              label="Last transfer"
              value={monthYear(lastMove.date)}
              sub={[lastMove.from && lastMove.to ? `${lastMove.from} → ${lastMove.to}` : lastMove.to ? `To ${lastMove.to}` : null, "TransferEx"].filter(Boolean).join(" · ")}
            />
          )}
          {lastTransfer && (
            <Cell
              label={lastMove ? "Last fee on record" : "Last transfer"}
              value={money(lastTransfer.fee_gbp)}
              sub={[
                monthYear(lastTransfer.date),
                lastTransfer.from && lastTransfer.to ? `${lastTransfer.from} → ${lastTransfer.to}` : null,
                lastTransfer.source,
              ].filter(Boolean).join(" · ")}
            />
          )}
          {player.market_value != null && (
            <Cell
              label="Market value"
              value={money(player.market_value, player.market_value_currency)}
              sub={[SOURCE[player.valuation_source ?? ""] ?? null, player.valuation_as_of ? monthYear(player.valuation_as_of) : null].filter(Boolean).join(" · ") || undefined}
            />
          )}
          {wage != null && (
            <Cell
              label="Wage"
              value={`${money(wage, ownWage ? undefined : player.wage_currency)}/wk`}
              valueClass="text-success-text"
              sub={wageSub}
            />
          )}
          {!isMyPlayer && contract?.release_clause != null && (
            <Cell label="Release clause" value={money(contract.release_clause)} sub="Can be triggered" />
          )}
        </div>
      )}

      {/* Collapsed unknown/empty optional facts */}
      {missing.length > 0 && (
        <p className="px-1 text-caption text-text-muted">
          {missing.join(" · ")}
        </p>
      )}
    </div>
  );
}
