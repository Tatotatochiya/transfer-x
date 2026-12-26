import { Link } from "react-router-dom";

import { timeTone } from "../../lib/timeLeft";
import { timeUntil, useDeadline } from "../../hooks/useDeadline";

/**
 * Shown on the Lite home and the dashboard once the window closes within
 * three days and the club has transfers open: the time left, how many wait
 * on the club, and a way into deadline-day mode. Amber, then red in the
 * last 24 hours.
 */
export default function DeadlineBanner({ lite = false }: { lite?: boolean }) {
  const { data } = useDeadline();
  if (!data?.window.deadline_mode || !data.window.closes_at || data.counts.open === 0) return null;
  const { open, needs_you: mine, at_risk: risky } = data.counts;
  const left = timeUntil(data.window.closes_at);
  const urgent = timeTone(data.window.closes_at) === "urgent";
  return (
    <div
      role="status"
      className={`flex flex-wrap items-center gap-3 ring-1 ${urgent ? "bg-danger-bg ring-danger-border" : "bg-warning-bg ring-warning-ring"} ${
        lite ? "px-5 py-4" : "mb-4 rounded-xl px-4 py-3"
      }`}
    >
      <span className="min-w-0 flex-1">
        <span className={`block font-bold ${urgent ? "text-danger-text" : "text-warning-text"} ${lite ? "text-headline" : "text-small"}`}>
          Deadline day: the window closes in {left}
        </span>
        <span className={`block text-text-secondary ${lite ? "text-section" : "text-small"}`}>
          {open} transfer{open === 1 ? "" : "s"} still open
          {mine ? `, ${mine} waiting on you` : ""}
          {risky ? `, ${risky} at risk` : ""}.
        </span>
      </span>
      <Link
        to="/deadline"
        className={`flex items-center rounded-xl bg-surface font-bold text-text no-underline ring-1 ring-input-border hover:bg-surface-inset ${
          lite ? "min-h-[3.25rem] px-6 text-section" : "min-h-11 px-4 text-body lg:min-h-0 lg:py-2"
        }`}
      >
        Open deadline day
      </Link>
    </div>
  );
}
