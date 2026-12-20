import { useState } from "react";

import { usePlayerFit } from "../../hooks/useAI";
import Spinner from "../ui/Spinner";

const SCORE_RING_R = 28;
const SCORE_RING_CIRC = 2 * Math.PI * SCORE_RING_R;

function ScoreRing({ score }: { score: number }) {
  const filled = (score / 100) * SCORE_RING_CIRC;
  const colour =
    score >= 70 ? "var(--color-success)" : score >= 45 ? "var(--color-warning-fill)" : "var(--color-danger)";
  const label =
    score >= 70 ? "Good fit" : score >= 45 ? "Possible fit" : "Poor fit";
  const labelColour =
    score >= 70 ? "text-success-text" : score >= 45 ? "text-warning-text" : "text-danger-text";

  return (
    <div className="flex items-center gap-4">
      <div className="relative shrink-0">
        <svg width="72" height="72" className="-rotate-90">
          <circle cx="36" cy="36" r={SCORE_RING_R} fill="none" stroke="var(--color-border)" strokeWidth="6" />
          <circle
            cx="36" cy="36" r={SCORE_RING_R}
            fill="none"
            stroke={colour}
            strokeWidth="6"
            strokeLinecap="round"
            strokeDasharray={`${filled} ${SCORE_RING_CIRC}`}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-headline font-bold text-text leading-none">{score}</span>
          <span className="text-small text-text-muted leading-none mt-0.5">/ 100</span>
        </div>
      </div>
      <div>
        <p className={`text-body font-bold ${labelColour}`}>{label}</p>
        <p className="text-small text-text-muted mt-0.5">Squad fit score</p>
      </div>
    </div>
  );
}

interface PlayerFitCardProps {
  playerId: string;
}

export function PlayerFitCard({ playerId }: PlayerFitCardProps) {
  const [enabled, setEnabled] = useState(false);
  const { data, isFetching, error } = usePlayerFit(playerId, enabled);

  if (!enabled) {
    return (
      <div className="flex h-full flex-col justify-between rounded-xl bg-ai-bg p-4 ring-1 ring-ai-ring shadow-[0_1px_2px_rgba(16,24,40,0.05)]">
        <div>
          <span className="text-caption font-bold text-ai-text">✦ AI Squad Fit</span>
          <p className="mt-1.5 text-small text-text-secondary">
            Check how well this player profiles against your squad depth and age curve.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setEnabled(true)}
          className="mt-3 w-full rounded-lg bg-accent px-3 py-2 text-caption font-semibold text-on-accent hover:bg-accent-hover transition-colors"
        >
          ✦ Analyse squad fit
        </button>
      </div>
    );
  }

  return (
    <div className="rounded-xl bg-surface ring-1 ring-ai-ring overflow-hidden shadow-[0_1px_2px_rgba(16,24,40,0.05)]">
      <div className="border-b border-rule bg-ai-bg px-4 py-3">
        <span className="text-body font-semibold text-ai-text">✦ AI Squad Fit</span>
      </div>

      {isFetching && (
        <div className="flex items-center gap-2 px-4 py-4 text-small text-text-muted">
          <Spinner size="sm" />
          Analysing fit…
        </div>
      )}

      {error && !isFetching && (
        <p className="px-4 py-3 text-small text-danger-text">
          {(error as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
            "Analysis failed."}
        </p>
      )}

      {data && !isFetching && (
        <div className="divide-y divide-rule-faint">
          {/* Score + verdict */}
          <div className="px-4 py-4">
            <ScoreRing score={data.fit_score} />
          </div>

          {/* Summary */}
          <div className="px-4 py-3">
            <p className="text-small leading-relaxed text-text-muted">{data.summary}</p>
          </div>

          {/* Strengths */}
          {data.strengths.length > 0 && (
            <div className="px-4 py-3">
              <p className="mb-2 text-caption font-semibold text-success-text">
                Strengths
              </p>
              <ul className="space-y-1.5">
                {data.strengths.map((s, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="mt-0.5 shrink-0 text-success-text">✓</span>
                    <span className="text-small text-text-secondary leading-snug">{s}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Concerns */}
          {data.concerns.length > 0 && (
            <div className="px-4 py-3">
              <p className="mb-2 text-caption font-semibold text-warning-text">
                Concerns
              </p>
              <ul className="space-y-1.5">
                {data.concerns.map((c, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="mt-0.5 shrink-0 text-warning-text">⚠</span>
                    <span className="text-small text-text-secondary leading-snug">{c}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
