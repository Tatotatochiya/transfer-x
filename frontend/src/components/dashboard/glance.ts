import { formatCompact } from "../../lib/utils";
import type { ClubFinance, ExpiringContractItem } from "../../types/api";
import type { SquadSummary } from "./squadSummary";

export interface GlanceFigure {
  key: "budget" | "wages" | "squad" | "contracts";
  label: string;
  value: string;
  sub: string;
  /** The line under the label names a problem. */
  warn: boolean;
  to: string;
}

const LOW_SHARE = 0.1;
/** A contract this close to its end, and not listed, is worth flagging. */
const URGENT_DAYS = 60;

function money(key: "budget" | "wages", label: string, remaining: unknown, total: unknown): GlanceFigure {
  const left = Number(remaining);
  const of = Number(total);
  const low = of > 0 && left / of < LOW_SHARE;
  return {
    key, label, to: "/club/finance",
    value: formatCompact(left),
    sub: low ? `Only ${Math.max(0, Math.round((left / of) * 100))}% left` : `of ${formatCompact(of)}`,
    warn: low,
  };
}

/**
 * The Dashboard's four figures (club-dashboard/simplified.md §4.3): transfer
 * budget free, wage room a week, squad and contracts ending. A problem shows
 * inside its figure, never as an extra row: a budget under 10% left, a
 * position short of its minimum, an unlisted contract within 60 days.
 */
export function glanceFigures(
  finance: ClubFinance | null | undefined,
  summary: SquadSummary,
  expiring: ExpiringContractItem[],
  /** Players with an open listing (a Set, or useOpenListings' map by player). */
  listedIds: { has(playerId: string): boolean },
  canAdmin = true,
  /** Players in the squad with no contract end date on record. */
  noEndDate = 0,
): GlanceFigure[] {
  const unset = (key: "budget" | "wages", label: string): GlanceFigure =>
    ({ key, label, value: "—", sub: canAdmin ? "Set budgets" : "No budget set", warn: false, to: "/club/finance" });
  const budget = finance
    ? money("budget", "Transfer budget free", finance.transfer_remaining, finance.transfer_budget_total)
    : unset("budget", "Transfer budget free");
  const wages = finance
    ? money("wages", "Wage room a week", finance.wage_remaining_weekly, finance.wage_budget_total_weekly)
    : unset("wages", "Wage room a week");

  const gaps = summary.gaps.map((g) => `${g.need} ${g.pos}`).join(", ");
  const squad: GlanceFigure = {
    key: "squad", label: "Squad", to: "/club", value: String(summary.count),
    sub: gaps ? `Need ${gaps}` : summary.averageAge != null ? `average age ${summary.averageAge}` : "players",
    warn: !!gaps,
  };

  const ending = expiring.filter((c) => c.days_remaining <= 180);
  const urgent = ending
    .filter((c) => c.days_remaining <= URGENT_DAYS && !listedIds.has(c.player_id))
    .sort((a, b) => a.days_remaining - b.days_remaining);
  // With no date for most of the squad, "None" would be a guess.
  const unknown = noEndDate > summary.count / 2;
  const contracts: GlanceFigure = {
    key: "contracts", label: "Contracts ending", to: "/club",
    value: ending.length ? String(ending.length) : unknown ? "Not known" : "None",
    sub: urgent.length
      ? `${urgent[0].player_name} in ${urgent[0].days_remaining} day${urgent[0].days_remaining === 1 ? "" : "s"}`
        + (urgent.length > 1 ? ` · +${urgent.length - 1} more` : "")
      : unknown ? `${noEndDate} contract${noEndDate === 1 ? "" : "s"} missing` : "in the next 6 months",
    warn: urgent.length > 0,
  };
  return [budget, wages, squad, contracts];
}
