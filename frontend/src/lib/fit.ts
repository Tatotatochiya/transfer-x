import type { FitVerdict } from "../types/api";

/** Squad fit in words (backend/app/ai/fit.py), on the player page and in a shortlist review. */
export const FIT_VERDICT: Record<FitVerdict, string> = {
  FILLS_A_GAP: "Fills a gap",
  UPGRADE: "An upgrade, not a need",
  COVER: "Cover",
  NOT_NEEDED: "Not needed",
};

export const fitVerdictText = (v: FitVerdict): string => (v === "FILLS_A_GAP" ? "text-success-text" : "text-text");
