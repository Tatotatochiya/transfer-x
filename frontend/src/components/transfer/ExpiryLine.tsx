import { useDeadlineCountdown } from "../../hooks/useDeadlineCountdown";
import { expiryWhen } from "../../lib/timeLeft";

/**
 * When an offer or deal runs out, and a live countdown to it (product ADR
 * 0014: by default, when the buying club's transfer window closes). Red in
 * the last day, unless it's `quiet`: not this viewer's to act on. The countdown ticks every second, so it is not announced:
 * the exact time is.
 */
export default function ExpiryLine({ at, label, quiet = false }: {
  at: string;
  /** "Offer expires", "Collapses unless completed by" */
  label: string;
  quiet?: boolean;
}) {
  const left = useDeadlineCountdown(at);
  const lastDay = !quiet && new Date(at).getTime() - Date.now() < 86_400_000;
  const passed = left.state === "expired";
  return (
    <p className={`flex flex-wrap items-baseline gap-x-2 text-small ${lastDay ? "text-danger-text" : "text-text-secondary"}`}>
      <span>
        <span className="font-semibold">{label}</span>{" "}
        <time dateTime={at}>{expiryWhen(at)}</time>
      </span>
      <span role="timer" aria-live="off" className={`font-semibold tabular-nums ${lastDay ? "" : "text-text"}`}>
        {passed ? "Time's up" : `${left.label} left`}
      </span>
    </p>
  );
}
