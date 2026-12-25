import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { FairValueSignal, PlayerDetail } from "../../types/api";
import { formatCompact } from "../../lib/utils";
import { POSITION_TARGETS } from "../dashboard/squadSummary";

type SquadPlayer = {
  id: string; position: string | null; age: number | null; market_value?: number | null;
  active_contract?: PlayerDetail["active_contract"];
};

const AGE_BANDS = [
  { label: "Under 21", test: (a: number) => a < 21 },
  { label: "21 to 25", test: (a: number) => a >= 21 && a <= 25 },
  { label: "26 to 29", test: (a: number) => a >= 26 && a <= 29 },
  { label: "30 and over", test: (a: number) => a >= 30 },
];

const WINDOWS = [
  { label: "Under 6 months", from: -Infinity, to: 6 },
  { label: "6 to 12 months", from: 6, to: 12 },
  { label: "1 to 2 years", from: 12, to: 24 },
];

const monthsUntil = (iso: string) => (new Date(iso).getTime() - Date.now()) / (30 * 86_400_000);
const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);

function ChartCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="bg-surface px-5 py-[18px] ring-1 ring-inset ring-border">
      <h3 className="text-section font-semibold text-text">{title}</h3>
      {children}
    </section>
  );
}

/** Grey bars: there's nothing here to act on. */
function Bars({ rows }: { rows: { label: string; size: number; value: string }[] }) {
  const max = Math.max(...rows.map((r) => r.size), 1);
  return (
    <ul className="mt-1 space-y-3">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[120px_minmax(0,1fr)_auto] items-center gap-3 text-body">
          <span className="text-text">{r.label}</span>
          <span aria-hidden className="h-3 bg-surface-inset">
            <span className="block h-full bg-text-secondary" style={{ width: `${(r.size / max) * 100}%` }} />
          </span>
          <span className="min-w-6 text-right font-semibold tabular-nums text-text">{r.value}</span>
        </li>
      ))}
    </ul>
  );
}

/**
 * The squad's ages, contracts ending and wages, at the top of My Club's Stats
 * tab (app-refresh 8.3). When most of the squad has no contract date or wage
 * a chart of the few that do would mislead, so it says what's missing.
 */
export default function SquadCharts({ players, fairValues, addContractTo }: {
  players: SquadPlayer[];
  /** Model valuations by player id, as on the squad list. */
  fairValues?: Record<string, FairValueSignal>;
  addContractTo?: string;
}) {
  const ages = players.map((p) => p.age).filter((a): a is number => a != null);
  const dated = players.filter((p) => p.active_contract?.end_date);
  const paid = players.filter((p) => p.active_contract?.wage_weekly != null);
  // The model's figure when it has one, else the vendor's (ADR 0002).
  const valueOf = (p: SquadPlayer) => Number(fairValues?.[p.id]?.fair_value ?? p.market_value ?? 0);

  const missing = (known: number, what: string) => {
    const none = players.length - known;
    if (none === 0) return null;
    return none > players.length / 2 ? (
      <>
        <p className="text-body text-text-muted">Shows once contracts are added. {none} of {players.length} players have none.</p>
        {addContractTo && <Link to={addContractTo} className="mt-1 inline-flex min-h-11 items-center text-body font-semibold text-accent hover:underline lg:min-h-0">Add contracts</Link>}
      </>
    ) : <p className="mt-3 text-small font-semibold text-warning-text">{none} {what} not known</p>;
  };
  const mostlyMissing = (known: number) => players.length - known > players.length / 2;

  return (
    <div className="mb-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3 xl:gap-5">
      <ChartCard title="Ages">
        {ages.length === 0 ? <p className="text-body text-text-muted">No ages are known yet.</p>
          : <Bars rows={AGE_BANDS.map((b) => { const n = ages.filter(b.test).length; return { label: b.label, size: n, value: String(n) }; })} />}
      </ChartCard>
      <ChartCard title="Contracts ending">
        {!mostlyMissing(dated.length) && (
          <Bars rows={WINDOWS.map((w) => {
            const inWindow = dated.filter((p) => { const m = monthsUntil(p.active_contract!.end_date!); return m >= w.from && m < w.to; });
            const worth = sum(inWindow.map(valueOf));
            return { label: w.label, size: inWindow.length, value: `${inWindow.length}${worth > 0 ? `, ${formatCompact(worth)}` : ""}` };
          })} />
        )}
        {missing(dated.length, dated.length === players.length - 1 ? "date" : "dates")}
      </ChartCard>
      <ChartCard title="Wages a week">
        {!mostlyMissing(paid.length) && (
          <Bars rows={POSITION_TARGETS.map((t) => {
            const wages = sum(players.filter((p) => p.position === t.pos).map((p) => Number(p.active_contract?.wage_weekly ?? 0)));
            return { label: t.label, size: wages, value: formatCompact(wages) };
          })} />
        )}
        {missing(paid.length, paid.length === players.length - 1 ? "wage" : "wages")}
      </ChartCard>
    </div>
  );
}
