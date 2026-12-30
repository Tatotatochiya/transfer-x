import type { FeasibilityBand } from "../types/api";

/** "Can we sign him?" in words, on the player page and in a shortlist. */
export const FEASIBILITY_BAND: Record<FeasibilityBand, string> = {
  FEASIBLE: "Feasible",
  CHALLENGING: "Challenging",
  UNLIKELY: "Unlikely",
  VERY_UNLIKELY: "Very unlikely",
  NOT_ENOUGH_INFORMATION: "Not enough information",
};

export const feasibilityText = (b: FeasibilityBand): string =>
  b === "FEASIBLE" ? "text-success-text" : b === "NOT_ENOUGH_INFORMATION" ? "text-text-secondary" : "text-text";
