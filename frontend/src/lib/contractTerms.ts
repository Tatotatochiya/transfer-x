import { formatDate } from "./utils";

/** "until 30 Jun 2031", or "for 4 years" on terms agreed before contracts had
 *  an end date. Null when neither is set. */
export function contractSpan(end: string | null | undefined, years: number | null | undefined): string | null {
  if (end) return `until ${formatDate(end)}`;
  return years != null ? `for ${years} year${years === 1 ? "" : "s"}` : null;
}
