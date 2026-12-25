/**
 * A form score's colour, everywhere it's shown (app-refresh 3.6). A low score
 * is amber, never red: red means time is short, or something went wrong.
 */
export function formText(score: number): string {
  if (score >= 65) return "text-success-text";
  if (score >= 40) return "text-text";
  return "text-warning-text";
}

/** The same bands for a bar's fill. */
export function formFill(score: number): string {
  if (score >= 65) return "bg-success";
  if (score >= 40) return "bg-text-secondary";
  return "bg-warning-fill";
}

/** "4 lower than before": the trend in words. Null when it hasn't moved. */
export function formTrendText(trend: number | null | undefined): string | null {
  const t = trend == null ? 0 : Math.round(Number(trend));
  return t === 0 ? null : `${Math.abs(t)} ${t > 0 ? "higher" : "lower"} than before`;
}
