import { useState } from "react";

import { useMarketRecommendations } from "../../hooks/useAI";
import { formatCompactCurrency, getApiError } from "../../lib/utils";
import type { PlayerRecommendation } from "../../types/api";
import Button from "../ui/Button";
import PlayerLink from "../ui/PlayerLink";
import Spinner from "../ui/Spinner";
import AIText from "./AIText";

function Pick({ p }: { p: PlayerRecommendation }) {
  const stats: [number | null, string][] = [
    [p.form, "form"], [p.appearances, "appearances"], [p.goals || null, p.goals === 1 ? "goal" : "goals"],
    [p.assists || null, p.assists === 1 ? "assist" : "assists"],
  ];
  return (
    <li className="border-t border-rule px-4 py-3 first:border-t-0">
      <div className="flex items-baseline justify-between gap-3">
        <p className="min-w-0 truncate text-body">
          <PlayerLink id={p.player_id} name={p.name} className="font-semibold text-text" />
          <span className="text-text-muted"> {[p.position, p.age, p.club].filter(Boolean).join(", ")}</span>
        </p>
        <span className="shrink-0 text-body font-bold tabular-nums text-text">{p.price ? formatCompactCurrency(p.price) : "Free"}</span>
      </div>
      <div className="flex items-baseline justify-between gap-3 text-small text-text-muted">
        <p className="flex flex-wrap gap-x-3">
          {stats.filter(([n]) => n != null).map(([n, label]) => (
            <span key={label}><strong className="font-semibold tabular-nums text-text">{n}</strong> {label}</span>
          ))}
        </p>
        <span className="shrink-0">{p.for_sale ? "For sale" : p.price ? "Estimate, not listed" : ""}</span>
      </div>
      {p.reason && <p className="mt-1 text-body text-text-secondary"><AIText>{p.reason}</AIText></p>}
    </li>
  );
}

/** Players in better form than yours, within budget; the AI picks the first few to look at. */
export function MarketRecommendationsPanel({ positionFilter, maxBudget }: { positionFilter?: string; maxBudget?: number }) {
  const [open, setOpen] = useState(true);
  const [enabled, setEnabled] = useState(false);
  const { data, isFetching, error, refetch } = useMarketRecommendations({ position: positionFilter, max_budget: maxBudget }, enabled);

  return (
    <div className="mb-4 bg-surface ring-1 ring-border">
      <div className="flex items-center justify-between gap-3 px-4 py-3">
        <div className="min-w-0">
          <p className="text-body font-semibold text-text">
            Recommended for you{data && !isFetching && <span className="text-small font-normal text-text-muted"> · written by AI</span>}
          </p>
          <p className="text-small text-text-muted">
            {data?.recommendations.length
              ? <>The first to look at, from <strong className="font-semibold text-text">{data.total_candidates.toLocaleString("en-GB")}</strong> in better form than your average in their position{data.budget != null && <> and within your <strong className="font-semibold text-text">{formatCompactCurrency(data.budget)}</strong></>}</>
              : "Players who would improve your squad, within your budget"}
          </p>
        </div>
        {!enabled
          ? <Button variant="secondary" size="sm" onClick={() => setEnabled(true)}>Find players</Button>
          : <Button variant="ghost" size="sm" onClick={() => setOpen((v) => !v)}>{open ? "Hide" : "Show"}</Button>}
      </div>
      {enabled && open && (
        <div className="border-t border-rule">
          {isFetching && <p role="status" className="flex items-center gap-2 px-4 py-4 text-small text-text-muted"><Spinner size="sm" /> Comparing players with your squad…</p>}
          {error && !isFetching && (
            <div className="px-4 py-3">
              <p className="mb-2 text-body text-danger-text">{getApiError(error, "We couldn't find players just now.")}</p>
              <Button variant="secondary" size="sm" onClick={() => refetch()}>Try again</Button>
            </div>
          )}
          {data && !isFetching && !error && (data.recommendations.length === 0
            ? <p className="px-4 py-4 text-body text-text-muted">Nobody within your budget is in better form than your own players here.</p>
            : <ul>{data.recommendations.map((p) => <Pick key={p.player_id} p={p} />)}</ul>)}
        </div>
      )}
    </div>
  );
}
