/** "3 hours left", "2 days left", "time's up": how long until a deadline,
 *  and whether that's urgent (under a day). */
export function timeLeft(iso: string | null | undefined): { text: string; urgent: boolean } | null {
  if (!iso) return null;
  const ms = new Date(iso).getTime() - Date.now();
  if (ms <= 0) return { text: "time's up", urgent: true };
  const hours = ms / 3_600_000;
  if (hours < 1) return { text: `${Math.max(1, Math.round(ms / 60_000))} minutes left`, urgent: true };
  if (hours < 24) return { text: `${Math.floor(hours)} hour${Math.floor(hours) === 1 ? "" : "s"} left`, urgent: true };
  const days = Math.floor(hours / 24);
  return { text: `${days} day${days === 1 ? "" : "s"} left`, urgent: false };
}

const HOUR = 3_600_000;
const DAY = 24 * HOUR;

export type TimeTone = "urgent" | "soon" | "plain";

/** How pressing a deadline is: red under 24 hours (or passed), amber for 1 or
 *  2 days, plain from 3. The one place those lines are drawn. */
export function timeTone(iso: string, now = Date.now()): TimeTone {
  const ms = new Date(iso).getTime() - now;
  return ms < DAY ? "urgent" : ms < 3 * DAY ? "soon" : "plain";
}

/** How long is left, short, rounded down: "45m", "23h", "1 day", "12 days".
 *  Null once it has passed. */
export function timeLeftShort(iso: string, now = Date.now()): string | null {
  const ms = new Date(iso).getTime() - now;
  if (ms <= 0) return null;
  if (ms < HOUR) return `${Math.max(1, Math.floor(ms / 60_000))}m`;
  if (ms < DAY) return `${Math.floor(ms / HOUR)}h`;
  const days = Math.floor(ms / DAY);
  return `${days} day${days === 1 ? "" : "s"}`;
}

/** The words on a time tag: "23h left", or "Time's up". A row that groups
 *  several offers says whose time it is: "First ends in 23h". Re-render it
 *  with useNow to keep it counting. */
export function timeLabel(iso: string, { first = false, now = Date.now() }: { first?: boolean; now?: number } = {}): string {
  const left = timeLeftShort(iso, now);
  if (left == null) return "Time's up";
  return first ? `First ends in ${left}` : `${left} left`;
}

/** "Mon 1 Sep 2026, 23:00", in the viewer's own time. */
export function expiryWhen(iso: string): string {
  return new Date(iso).toLocaleString("en-GB", {
    weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}
