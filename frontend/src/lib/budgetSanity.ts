import { formatCompact } from "./utils";

// The biggest Premier League wage bills are about £4M a week (≈ £200M a
// year). A weekly budget above this is far more likely a yearly figure
// stored as a weekly one than a real one.
export const WEEKLY_WAGE_SANITY_LIMIT = 5_000_000;

const WEEKS = 52;

/** The weekly budget the app stores, to the penny, from the yearly one people type. */
export function weeklyFromYearly(yearly: string | number): number {
  return Math.round((Number(yearly) / WEEKS) * 100) / 100;
}

/** To the pound: £900,000 a week shows as 46,800,000 a year. */
export function yearlyFromWeekly(weekly: number): number {
  return Math.round(weekly * WEEKS);
}

/**
 * A question about a wage budget that looks wrong, or null. It never blocks a
 * save (review R-17: Arsenal's was £230M a week, and nothing said so).
 *
 * `held` is the club's wages now: contracts, and deals under way. `times` is
 * how far above it a budget is worth asking about; staff budgets are usually
 * about 1.3 times the bill.
 */
export function wageBudgetWarning(weekly: number, held = 0, times = 3): string | null {
  if (!Number.isFinite(weekly) || weekly <= 0) return null;
  if (weekly > WEEKLY_WAGE_SANITY_LIMIT) {
    return `${formatCompact(weekly)} a week is ${formatCompact(weekly * WEEKS)} a year. The biggest Premier League wage bills are about £4M a week.`;
  }
  if (held > 0 && weekly > held * times) {
    return `${formatCompact(weekly)} a week is ${Math.round(weekly / held)} times the club's wages now, ${formatCompact(held)} a week.`;
  }
  return null;
}
