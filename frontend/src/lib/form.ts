/**
 * A form score's text colour, everywhere it's shown. The player page used two
 * scales, so one score was amber at the top and green below (review R-18).
 */
export function formText(score: number): string {
  if (score >= 75) return "text-success-text";
  if (score >= 55) return "text-success-text-alt";
  if (score >= 35) return "text-warning-text";
  return "text-danger-text";
}
