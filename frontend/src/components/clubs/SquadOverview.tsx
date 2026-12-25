import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { ClubFinance, PlayerDetail } from "../../types/api";
import { formatCompact } from "../../lib/utils";
import { buttonClasses } from "../ui/Button";
import { StatusCardFrame } from "../transfer/StatusCardShell";

/** GET /clubs/me/squad-check, as far as My Club needs it. */
export interface SquadCheckSummary {
  needs_attention: number;
  without_contract: number;
  players: { player_id: string; issues: string[] }[];
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** What to do about missing contracts, or who can (app-refresh 8.3). */
export function MissingContractsPanel({ check, canAdd }: { check: SquadCheckSummary; canAdd: boolean }) {
  const { without_contract: without, needs_attention: attention } = check;
  if (attention === 0) return null;
  const headline = canAdd
    ? without > 0 ? `Add contracts for ${plural(without, "player")}` : `Finish ${plural(attention, "contract")}`
    : without > 0 ? `${plural(without, "player has", "players have")} no contract` : `${plural(attention, "contract isn’t", "contracts aren’t")} finished`;
  return (
    <StatusCardFrame labelledBy="missing-contracts" tone={canAdd ? "you" : "wait"} className="mb-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between sm:gap-5">
        <div className="min-w-0">
          <h2 id="missing-contracts" className="text-section font-semibold text-text">{headline}</h2>
          <p className="text-body text-text-secondary">
            Until then, contract dates and wage room can’t be relied on.
            {!canAdd && " Your owner, Sporting Director or Finance can add them."}
          </p>
        </div>
        <Link to="/club/squad-check" className={`shrink-0 whitespace-nowrap ${buttonClasses(canAdd ? "primary" : "secondary", "lg")}`}>
          {canAdd ? (without > 0 ? "Add contracts" : "Finish contracts") : "See who"}
        </Link>
      </div>
    </StatusCardFrame>
  );
}

function Figure({ label, value, note, warn = false, over = false }: { label: string; value: string; note?: ReactNode; warn?: boolean; over?: boolean }) {
  return (
    <div className="border-rule px-4 py-4 odd:border-r sm:px-5 lg:py-[18px] [&:nth-child(n+3)]:border-t md:border-r md:last:border-r-0 md:[&:nth-child(n+3)]:border-t-0">
      <dt className="text-small text-text-secondary">{label}</dt>
      <dd className={`text-headline font-bold tabular-nums ${over ? "text-warning-text" : "text-text"}`}>{value}</dd>
      {note && <dd className={`text-small ${warn ? "font-semibold text-warning-text" : "text-text-muted"}`}>{note}</dd>}
    </div>
  );
}

/** The squad's four figures, each saying what isn't known behind it. */
export function SquadFigures({ players, total, loanedIn, check, finance }: {
  players: PlayerDetail[];
  total: number;
  /** Players we've borrowed: their contract here is only the loan. */
  loanedIn: { has: (id: string) => boolean };
  check?: SquadCheckSummary;
  finance?: ClubFinance | null;
}) {
  const ages = players.map((p) => p.age).filter((a): a is number => a != null);
  const cutoff = Date.now() + 365 * 86_400_000;
  const ending = players.filter((p) => !loanedIn.has(p.id) && p.active_contract?.end_date && Date.parse(p.active_contract.end_date) < cutoff).length;
  const lacking = (...issues: string[]) => check?.players.filter((p) => p.issues.some((i) => issues.includes(i))).length ?? 0;
  const datesUnknown = lacking("NO_CONTRACT", "NO_END_DATE");
  const wagesUnknown = lacking("NO_CONTRACT", "NO_WAGE");
  return (
    <dl className="mb-6 grid grid-cols-2 bg-surface ring-1 ring-inset ring-border md:grid-cols-4">
      <Figure label="Players" value={String(total)}
        note={ages.length > 0 && `average age ${(ages.reduce((a, b) => a + b, 0) / ages.length).toFixed(1)}`} />
      <Figure label="Contracts ending in a year" value={String(ending)} warn note={datesUnknown > 0 && `${datesUnknown} not known`} />
      <Figure label="Transfer budget left" value={finance ? formatCompact(Number(finance.transfer_remaining)) : "Not set"}
        over={!!finance && Number(finance.transfer_remaining) < 0} note={finance && `of ${formatCompact(Number(finance.transfer_budget_total))}`} />
      <Figure label="Wage room a week" value={finance ? formatCompact(Number(finance.wage_remaining_weekly)) : "Not set"}
        over={!!finance && Number(finance.wage_remaining_weekly) < 0} warn={wagesUnknown > 0}
        note={wagesUnknown > 0 ? `${plural(wagesUnknown, "wage")} not known` : finance && `of ${formatCompact(Number(finance.wage_budget_total_weekly))}`} />
    </dl>
  );
}
