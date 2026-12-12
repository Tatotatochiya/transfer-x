import type { TransferWindowStatus } from "../../types/api";

/** "in 12 days", "in 5 hours", "today": how far off a date is, for a sentence. */
export function inTime(iso: string, now: number = Date.now()): string {
  const ms = new Date(iso).getTime() - now;
  if (ms <= 0) return "today";
  const hours = ms / 3_600_000;
  if (hours < 1) return "within the hour";
  if (hours < 24) {
    const h = Math.floor(hours);
    return `in ${h} hour${h === 1 ? "" : "s"}`;
  }
  const days = Math.floor(hours / 24);
  return `in ${days} day${days === 1 ? "" : "s"}`;
}

/**
 * The Dashboard header's window line (club-dashboard/simplified.md §4.1):
 * nothing when windows aren't enforced, the open window's close, the next
 * one's opening, or "Window closed".
 */
export function windowLine(status: TransferWindowStatus | undefined, now: number = Date.now()): string | null {
  if (!status || !status.enforced) return null;
  if (status.is_open && status.current_window) {
    return `${status.current_window.name} closes ${inTime(status.current_window.closes_at, now)}`;
  }
  if (status.next_window) return `${status.next_window.name} opens ${inTime(status.next_window.opens_at, now)}`;
  return "Window closed";
}
