import { wageBudgetWarning, weeklyFromYearly } from "../../lib/budgetSanity";
import { formatCompact, formatCurrency } from "../../lib/utils";
import CurrencyInput from "../ui/CurrencyInput";

/**
 * A club's wage budget, typed as the yearly figure clubs plan in, with the
 * weekly one the app stores beside it (review R-17). It asks about a figure
 * far from the club's wages, and says when one is too low to save.
 */
export default function WageBudgetField({ id, yearly, onChange, held = 0, required }: {
  id: string;
  yearly: string;
  onChange: (yearly: string) => void;
  /** Wages a week already held, for a club that has some. */
  held?: number;
  required?: boolean;
}) {
  const weekly = weeklyFromYearly(yearly);
  const typed = yearly !== "" && weekly > 0;
  const warning = typed && weekly < held
    ? `That's below the ${formatCurrency(held)} a week already held, so it can't be saved. Is it a weekly figure? This one is a year.`
    : wageBudgetWarning(weekly, held);
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-caption text-text-muted">Wage budget a year (£)</label>
      <CurrencyInput
        id={id}
        value={yearly}
        onChange={onChange}
        required={required}
        placeholder="e.g. 120,000,000"
        aria-describedby={`${id}-week`}
        className="w-full rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-warning-fill"
      />
      <p id={`${id}-week`} className="mt-1 text-small text-text-muted">
        {typed ? `${formatCurrency(weekly)} a week` : "The app divides it by 52."}
        {held > 0 && ` · ${formatCompact(held)} a week held now`}
      </p>
      {warning && (
        <p role="status" className="mt-1.5 rounded-md bg-warning-bg px-2.5 py-1.5 text-caption text-warning-text ring-1 ring-warning-ring">{warning}</p>
      )}
    </div>
  );
}
