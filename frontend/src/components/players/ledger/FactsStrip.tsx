import { useState, type ReactNode } from "react";

import { formText, formTrendText } from "../../../lib/form";
import { parseValuation } from "../../../lib/money";
import { formatCompact } from "../../../lib/utils";
import type { ClubFinance, FairValueSignal, PlayerDetail } from "../../../types/api";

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

/** "2 years 6 months left". */
function timeLeftInFull(months: number): string {
  if (months <= 0) return "Ending";
  const part = (n: number, word: string) => (n ? `${n} ${word}${n === 1 ? "" : "s"}` : "");
  return `${[part(Math.floor(months / 12), "year"), part(months % 12, "month")].filter(Boolean).join(" ")} left`;
}

function Fact({ label, value, valueClass = "text-text", sub, subClass = "text-text-muted", className = "", children }: {
  label: string;
  value?: ReactNode;
  valueClass?: string;
  sub?: ReactNode;
  subClass?: string;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <div className={`min-w-0 bg-surface px-4 py-4 @xl:px-5 ${className}`}>
      <p className="text-small text-text-secondary">{label}</p>
      {value != null && <p className={`text-title font-bold tabular-nums ${valueClass}`}>{value}</p>}
      {sub && <p className={`text-small ${subClass}`}>{sub}</p>}
      {children}
    </div>
  );
}

/** Words where a figure isn't known, smaller than the figures around them. */
const Words = ({ children }: { children: ReactNode }) => <span className="text-section font-semibold text-text-secondary">{children}</span>;

function ModelValue({ fairValue, signedIn, className }: { fairValue: FairValueSignal | null; signedIn: boolean; className: string }) {
  if (!fairValue) {
    return <Fact label="Model value" className={className} value={<Words>{signedIn ? "None yet" : "Sign in to see it"}</Words>}
      sub={signedIn ? "Not enough recent data" : undefined} />;
  }
  const [low, mid, high] = [fairValue.fair_value_low, fairValue.fair_value, fairValue.fair_value_high].map(Number);
  const range = !fairValue.free_transfer_likely && high > low;
  const at = Math.max(2, Math.min(98, ((mid - low) / (high - low)) * 100));
  return (
    <Fact label="Model value" className={className}
      value={<>{formatCompact(mid)}{fairValue.confidence === "LOW" && <span className="ml-2 text-small font-normal text-text-muted">Low confidence</span>}</>}
      sub={fairValue.free_transfer_likely ? "Free transfer likely" : undefined}>
      {range && (
        <>
          <div aria-hidden className="relative mt-2.5 h-2 bg-border">
            <span className="absolute -top-1 h-4 w-2.5 -translate-x-1/2 bg-text" style={{ left: `${at}%` }} />
          </div>
          <p className="mt-2 flex flex-wrap justify-between gap-x-2 text-caption tabular-nums text-text-muted">
            <span>{formatCompact(low)} low</span>
            <span>{formatCompact(high)} high</span>
          </p>
        </>
      )}
    </Fact>
  );
}

/** Your own valuation of your player, edited in place. */
function YourValue({ player, pending, onSave, className }: {
  player: PlayerDetail; pending: boolean; onSave: (value: number | null) => void; className: string;
}) {
  const contract = player.active_contract;
  const value = contract?.club_valuation ?? null;
  const [draft, setDraft] = useState<string | null>(null);
  const link = "-my-2 inline-flex min-h-11 items-center text-small font-semibold text-accent hover:underline lg:my-0 lg:min-h-0";

  if (!contract) return <Fact label="Your value" className={className} value={<Words>Not set</Words>} sub="Record his contract first" />;
  if (draft == null) {
    return (
      <Fact label="Your value" className={className} value={value != null ? formatCompact(Number(value)) : <Words>Not set</Words>}>
        <button type="button" className={link}
          onClick={() => setDraft(value != null ? String(+(Number(value) / 1e6).toFixed(2)) : "")}>
          {value != null ? "Edit your value" : "Set your value"}
        </button>
      </Fact>
    );
  }
  return (
    <Fact label="Your value" className={className}>
      <form className="mt-1" onSubmit={(e) => {
        e.preventDefault();
        const next = parseValuation(draft);
        if (next === undefined) return;
        onSave(next);
        setDraft(null);
      }}>
        <span className="flex items-center gap-1.5">
          <span aria-hidden className="text-body text-text-muted">£</span>
          <input
            autoFocus
            aria-label="Club valuation in millions of pounds"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Escape") setDraft(null); }}
            placeholder="22"
            className="min-h-11 w-20 min-w-0 bg-surface px-2 text-input tabular-nums text-text ring-1 ring-input-border focus:outline-none focus:ring-accent lg:min-h-8 lg:text-body"
          />
          <span aria-hidden className="text-body text-text-muted">M</span>
        </span>
        <span className="flex gap-4">
          <button type="submit" disabled={pending} className="inline-flex min-h-11 items-center text-small font-semibold text-accent hover:underline lg:min-h-8">Save</button>
          <button type="button" onClick={() => setDraft(null)} className="inline-flex min-h-11 items-center text-small text-text-secondary hover:text-text lg:min-h-8">Cancel</button>
        </span>
      </form>
    </Fact>
  );
}

// The narrow facts share a row under the model's value, or sit beside it.
const COLUMNS: Record<number, string> = {
  2: "grid-cols-2 @4xl:grid-cols-[1.5fr_1fr_1fr]",
  3: "grid-cols-2 @xl:grid-cols-3 @4xl:grid-cols-[1.5fr_1fr_1fr_1fr]",
};
const MODEL: Record<number, string> = { 2: "col-span-2 @4xl:col-span-1", 3: "col-span-2 @xl:col-span-3 @4xl:col-span-1" };

/**
 * What he's worth and how long for, in one card (app-refresh 8.1): the
 * model's value and its range, what paying it would leave you (or, for your
 * own player, your value), his contract and his form.
 */
export default function FactsStrip({
  player, fairValue, form, isMyPlayer, signedIn = true, showModel = true, finance = null, valuationPending, onSaveValuation,
}: {
  player: PlayerDetail;
  fairValue: FairValueSignal | null;
  form: { score: number | null; trend: number | null };
  isMyPlayer: boolean;
  signedIn?: boolean;
  /** False for player accounts, which are never shown the model's value. */
  showModel?: boolean;
  /** The viewer's club budget, when they have one and he isn't theirs. */
  finance?: Pick<ClubFinance, "transfer_remaining"> | null;
  valuationPending: boolean;
  onSaveValuation: (value: number | null) => void;
}) {
  const end = player.active_contract?.end_date ?? player.contract_expiry ?? null;
  const months = end ? monthsRemaining(end) : null;
  const freeAgent = player.status === "FREE_AGENT";

  // A free agent costs no fee, so there's nothing to take off.
  const free = finance ? Number(finance.transfer_remaining) : null;
  const left = free != null && fairValue && !isMyPlayer && !freeAgent ? free - Number(fairValue.fair_value) : null;

  const hasMoney = isMyPlayer || left != null;
  const narrow = hasMoney ? 3 : 2;
  const model = showModel ? MODEL[narrow] : "";

  return (
    <section aria-label="Key facts" className="@container bg-rule ring-1 ring-border">
      <div className={`grid gap-px ${showModel ? COLUMNS[narrow] : "grid-cols-2"}`}>
        {showModel && <ModelValue fairValue={fairValue} signedIn={signedIn} className={model} />}
        {isMyPlayer ? (
          <YourValue player={player} pending={valuationPending} onSave={onSaveValuation} className="" />
        ) : left != null && (
          <Fact label="If you paid that" value={formatCompact(Math.abs(left))}
            valueClass={left < 0 ? "text-warning-text" : "text-text"}
            sub={left < 0 ? "more than you have" : `left of your ${formatCompact(free)}`}
            subClass={left < 0 ? "font-semibold text-warning-text" : "text-text-muted"} />
        )}
        <Fact label="Contract"
          value={end ? monthYear(end) : <Words>{freeAgent ? "None" : signedIn ? "Not known" : "Sign in to see it"}</Words>}
          sub={months != null ? timeLeftInFull(months) : undefined}
          subClass={months != null && months <= 6 ? "font-semibold text-warning-text" : "text-text-muted"} />
        <Fact label="Form, last 5 games" className={narrow === 3 ? "col-span-2 @xl:col-span-1" : ""}
          value={form.score == null ? <Words>None yet</Words> : Math.round(form.score)}
          valueClass={form.score == null ? "" : formText(Math.round(form.score))}
          sub={formTrendText(form.trend)} />
      </div>
    </section>
  );
}
