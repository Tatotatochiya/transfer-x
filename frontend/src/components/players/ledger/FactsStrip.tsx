import { useState, type ReactNode } from "react";

import { parseValuation } from "../../../lib/money";
import { formatCompactIn, formatCurrency } from "../../../lib/utils";
import type { FairValueSignal, LastTransfer, PlayerDetail } from "../../../types/api";

/**
 * The player profile facts strip (docs/feature_spec/ui-ux-overhaul-and-fixes §4 P2-D):
 * High-signal populated figures get full cells (Model value, Contract, Form,
 * own-club Valuation, and any populated Last transfer / Market value / Wage /
 * Release clause). Unknown/empty optional figures collapse into one compact
 * muted metadata line below the strip so above-the-fold stays sharp.
 */

const money = (raw: number | string | null | undefined, currency?: string | null) => {
  if (raw == null || raw === "" || Number.isNaN(Number(raw))) return "—";
  const v = Number(raw);
  const sym = currency === "EUR" ? "€" : currency === "USD" ? "$" : "£";
  return formatCompactIn(sym, v);
};
const monthYear = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { month: "short", year: "numeric" });

function timeLeft(iso: string): string {
  const end = new Date(iso);
  const now = new Date();
  let months = (end.getFullYear() - now.getFullYear()) * 12 + end.getMonth() - now.getMonth();
  if (months <= 0) return "Ending";
  const years = Math.floor(months / 12);
  months %= 12;
  return [years ? `${years} yr` : "", months ? `${months} mo` : ""].filter(Boolean).join(" ") + " left";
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

export default function FactsStrip({
  player, fairValue, form, isMyPlayer, valuationPending, onSaveValuation, lastTransfer,
}: {
  lastTransfer?: LastTransfer | null;
  player: PlayerDetail;
  fairValue: FairValueSignal | null;
  form: { score: number | null; trend: number | null };
  isMyPlayer: boolean;
  valuationPending: boolean;
  onSaveValuation: (value: number | null) => void;
}) {
  const contract = player.active_contract;
  const end = contract?.end_date ?? player.contract_expiry ?? null;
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

  // Collect empty/unknown optional facts into one muted metadata line.
  const missing: string[] = [];
  if (!lastTransfer) missing.push("Last transfer: No fee on record");
  if (player.market_value == null) missing.push("Market value: Not on record");
  if (wage == null) missing.push("Wage: Not public");
  if (!isMyPlayer && contract?.release_clause == null) missing.push("Release clause: None on record");

  return (
    <div className="space-y-1.5">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] overflow-hidden rounded-[10px] bg-surface ring-1 ring-border">
        <Cell
          label="Model value"
          value={fairValue ? money(fairValue.fair_value) : "—"}
          sub={
            !fairValue
              ? "Not enough recent data"
              : fairValue.free_transfer_likely
              ? "Free transfer likely"
              : `Range ${money(fairValue.fair_value_low)}–${money(fairValue.fair_value_high)}`
          }
        />
        {lastTransfer && (
          <Cell
            label="Last transfer"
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
        <Cell
          label="Contract"
          value={end ? monthYear(end) : "—"}
          sub={isMyPlayer && contract?.start_date ? `Started ${monthYear(contract.start_date)}` : end ? timeLeft(end) : undefined}
        />
        {wage != null && (
          <Cell
            label="Wage"
            value={`${money(wage, ownWage ? undefined : player.wage_currency)}/wk`}
            valueClass="text-success-text"
            sub={wageSub}
          />
        )}
        {isMyPlayer ? (
          <div className="flex min-w-0 flex-col gap-0.5 px-3.5 py-2.5 shadow-[-1px_0_0_var(--color-rule-faint)]">
            <span className="text-caption font-semibold text-text-secondary">Club valuation</span>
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
                className={contract?.club_valuation != null
                  ? "truncate text-left text-body font-bold tabular-nums text-text hover:text-accent disabled:cursor-default disabled:hover:text-text"
                  : "self-start rounded-md bg-accent-bg px-2 py-0.5 text-caption font-semibold text-accent ring-1 ring-accent-ring hover:bg-accent-bg-strong disabled:cursor-not-allowed disabled:opacity-60"}
              >
                {contract?.club_valuation != null
                  ? <>{formatCurrency(contract.club_valuation)} <span aria-hidden="true">✎</span></>
                  : "Set valuation"}
              </button>
            )}
            <span className="truncate text-small text-text-muted">
              {contract ? "Only your club sees this" : "Needs his contract on record"}
            </span>
          </div>
        ) : contract?.release_clause != null ? (
          <Cell label="Release clause" value={money(contract.release_clause)} sub="Can be triggered" />
        ) : null}
        <Cell
          label="Form"
          value={
            form.score == null ? "—" : (
              <>
                {Math.round(form.score)}{" "}
                {form.trend != null && form.trend !== 0 && <span aria-label={form.trend > 0 ? "rising" : "falling"}>{form.trend > 0 ? "▲" : "▼"}</span>}
              </>
            )
          }
          valueClass={form.score == null ? "text-text" : form.score >= 60 ? "text-success-text" : form.score >= 40 ? "text-text" : "text-warning-text"}
          sub="Last 5 games"
        />
      </div>
      {missing.length > 0 && (
        <p className="px-1 text-caption text-text-muted">
          {missing.join(" · ")}
        </p>
      )}
    </div>
  );
}
