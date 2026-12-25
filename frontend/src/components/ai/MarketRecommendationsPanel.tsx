import { useState } from "react";
import { Link } from "react-router-dom";

import { useMarketRecommendations } from "../../hooks/useAI";
import { positionVariant } from "../../lib/badges";
import type { PlayerPosition } from "../../types/enums";
import { formText } from "../../lib/form";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import Spinner from "../ui/Spinner";

interface MarketRecommendationsPanelProps {
  positionFilter?: string;
  maxBudget?: number;
}

export function MarketRecommendationsPanel({
  positionFilter,
  maxBudget,
}: MarketRecommendationsPanelProps) {
  const [open, setOpen] = useState(true);
  const [enabled, setEnabled] = useState(false);

  const { data, isFetching, error } = useMarketRecommendations(
    { position: positionFilter, max_budget: maxBudget },
    enabled,
  );

  return (
    <div className="mb-4 rounded-xl bg-surface ring-1 ring-border">
      <div className="flex items-center justify-between gap-3 px-4 py-3">
        <div className="min-w-0">
          <p className="text-body font-semibold text-text">Recommended for you</p>
          <p className="text-small text-text-muted">
            Written by AI, from your squad and {data ? `${data.total_candidates} players` : "the players"} on the market
          </p>
        </div>
        <div className="flex items-center gap-2">
          {!enabled ? (
            <Button variant="secondary" size="sm" onClick={() => setEnabled(true)}>Generate</Button>
          ) : (
            <button
              onClick={() => setOpen((v) => !v)}
              className="text-small text-text-muted hover:text-text-secondary transition-colors"
            >
              {open ? "Hide" : "Show"}
            </button>
          )}
        </div>
      </div>

      {enabled && open && (
        <div className="border-t border-rule">
          {isFetching && (
            <div className="flex items-center gap-2 px-4 py-4 text-small text-text-muted">
              <Spinner size="sm" />
              Finding best fits for your squad…
            </div>
          )}

          {error && !isFetching && (
            <p className="px-4 py-3 text-body text-danger-text">
              {(error as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
                "Failed to fetch recommendations."}
            </p>
          )}

          {data && !isFetching && data.recommendations.length === 0 && (
            <p className="px-4 py-4 text-small text-text-muted">
              No matching players on the market right now.
            </p>
          )}

          {data && !isFetching && data.recommendations.length > 0 && (
            <ul className="divide-y divide-rule-faint">
              {data.recommendations.map((rec) => (
                <li key={rec.player_id} className="flex items-center gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="mb-0.5 flex items-center gap-2">
                      <Link
                        to={`/players/market/${rec.player_id}`}
                        className="truncate text-body font-semibold text-text hover:text-accent transition-colors"
                      >
                        {rec.name}
                      </Link>
                      {rec.position && (
                        <Badge variant={positionVariant(rec.position as PlayerPosition)}>
                          {rec.position}
                        </Badge>
                      )}
                    </div>
                    <p className="text-small text-text-muted leading-relaxed">{rec.reason}</p>
                  </div>
                  <span className={`shrink-0 text-small font-semibold tabular-nums ${formText(rec.fit_score)}`}>Fit {rec.fit_score}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
