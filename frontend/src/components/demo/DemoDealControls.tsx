import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import api from "../../lib/api";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../context/ToastContext";
import { getApiError } from "../../lib/utils";

/** The house's next move (backend demo/house.py `deal_move`). */
interface DealMove {
  kind: string;
  who: string;
  /** What its rules would do: "Propose a 5% commission, paid by the buying club". */
  rules: string;
  choices: string[];
  default: string;
  /** The figures it would use, as decimal strings: commission_pct (0.05), wage_weekly, length_years. */
  values: Record<string, string>;
}

interface DealDemo { in_demo: boolean; can_adopt?: boolean; adopt_reason?: string | null; move?: DealMove | null }

const CHOICE: Record<string, string> = {
  go: "Go ahead", propose: "Propose", accept: "Accept", counter: "Counter", pass: "Pass the medical", fail: "Fail the medical",
};
// Figures the tester can change, shown in the units people use.
const FIELDS: Record<string, { label: string; toShown: (v: string) => string; fromShown: (v: string) => number }> = {
  commission_pct: { label: "Commission %", toShown: (v) => String(+(Number(v) * 100).toFixed(2)), fromShown: (v) => Number(v) / 100 },
  wage_weekly: { label: "Wage £/wk", toShown: (v) => String(Math.round(Number(v))), fromShown: Number },
  length_years: { label: "Years", toShown: (v) => String(Math.round(Number(v))), fromShown: Number },
};

/**
 * Demo mode, on a deal page:
 * - a deal in your own demo where the house has the next move: who, what its
 *   rules say, and a choice of move with its figures (commission, wage,
 *   years; pass or fail the medical), or "Make them move now" to follow its
 *   rules (backend demo/house.py `deal_move`, `make_deal_move`);
 * - waiting on the other side with no house move known: make it now;
 * - a deal your club is part of, with a demo open, that isn't in it: add it,
 *   so TransferEx plays its agent and player and Reset puts it back
 *   (demo/service.py `adopt_deal`).
 * Hidden otherwise.
 */
export default function DemoDealControls({ dealId, waiting, waitingOn }: {
  dealId: string;
  /** The status card's tone is "wait": someone else holds the move. */
  waiting: boolean;
  /** "Waiting on the agent", from the status card. */
  waitingOn: string;
}) {
  const { canDemo } = useAuth();
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const { data } = useQuery<DealDemo>({
    queryKey: ["demo", "deal", dealId],
    queryFn: () => api.get<DealDemo>(`/demo/deals/${dealId}`).then((r) => r.data),
    enabled: canDemo,
    refetchInterval: 10_000,  // the house may move on its own, or the tester elsewhere
  });
  const adopt = useMutation({
    mutationFn: () => api.post(`/demo/deals/${dealId}/adopt`),
    onSuccess: () => {
      queryClient.invalidateQueries();
      addToast("Added to your demo. TransferEx plays the agent and the player now.", "success");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't add it to your demo."), "error"),
  });
  const [edited, setEdited] = useState<Record<string, string>>({});
  const make = useMutation({
    mutationFn: (body?: { choice: string; values: Record<string, number> }) =>
      body ? api.post(`/demo/deals/${dealId}/make`, body) : api.post(`/demo/deals/${dealId}/make`),
    onSuccess: () => {
      setEdited({});
      queryClient.invalidateQueries();
      addToast("Done. They've made their move.", "success");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't make that move."), "error"),
  });
  if (data && !data.in_demo && (data.can_adopt || data.adopt_reason)) {
    return (
      <div role="region" aria-label="Demo controls" className="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-xl bg-warning-bg px-4 py-3 text-small ring-1 ring-warning-ring">
        <div className="min-w-0">
          <p className="font-semibold text-text">Demo: play the other side of this deal</p>
          <p className="mt-0.5 text-text-secondary">
            {data.can_adopt
              ? "TransferEx plays the agent and the player from now on. Reset puts this deal back as it is now."
              : data.adopt_reason}
          </p>
        </div>
        {data.can_adopt && (
          <button
            type="button"
            disabled={adopt.isPending}
            onClick={() => adopt.mutate()}
            className="rounded-lg bg-surface px-3 py-1 font-semibold text-text ring-1 ring-border hover:ring-accent disabled:opacity-60"
          >
            Add to my demo
          </button>
        )}
      </div>
    );
  }
  const move = data?.in_demo ? data.move : null;
  if (move) {
    const shown = (k: string) => edited[k] ?? FIELDS[k]?.toShown(move.values[k]) ?? move.values[k];
    const values = () => Object.fromEntries(Object.keys(move.values).map((k) => [k, FIELDS[k] ? FIELDS[k].fromShown(shown(k)) : Number(shown(k))]));
    // A figure matters for these: proposing, or countering.
    const withFigures = (c: string) => c === "propose" || c === "counter";
    return (
      <div role="region" aria-label="Demo controls" className="mt-3 rounded-xl bg-warning-bg px-4 py-3 text-small ring-1 ring-warning-ring">
        <p className="font-semibold text-text">Demo: {move.who} to move</p>
        <p className="mt-0.5 text-text-secondary">Its rules say: {move.rules}. Choose its move, or let it follow its rules. Reset undoes it like everything else.</p>
        {Object.keys(move.values).length > 0 && (
          <div className="mt-2 flex flex-wrap gap-2">
            {Object.keys(move.values).map((k) => (
              <label key={k} className="flex items-center gap-1 text-text-secondary">
                {FIELDS[k]?.label ?? k}
                <input
                  type="number"
                  min="0"
                  value={shown(k)}
                  onChange={(e) => setEdited((x) => ({ ...x, [k]: e.target.value }))}
                  aria-label={FIELDS[k]?.label ?? k}
                  className="w-24 rounded-lg bg-surface px-2 py-1 text-input lg:text-body text-text ring-1 ring-input-border"
                />
              </label>
            ))}
          </div>
        )}
        <div className="mt-2 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={make.isPending}
            onClick={() => make.mutate(undefined)}
            className="rounded-lg bg-surface px-3 py-1 font-semibold text-text ring-1 ring-border hover:ring-accent disabled:opacity-60"
          >
            Make them move now
          </button>
          {move.choices.filter((c) => c !== "go").map((c) => (
            <button
              key={c}
              type="button"
              disabled={make.isPending}
              onClick={() => make.mutate({ choice: c, values: withFigures(c) ? values() : {} })}
              className="rounded-lg bg-surface px-3 py-1 font-semibold text-text ring-1 ring-border hover:ring-accent disabled:opacity-60"
            >
              {CHOICE[c] ?? c}{withFigures(c) ? " with these figures" : ""}
            </button>
          ))}
        </div>
      </div>
    );
  }
  if (!data?.in_demo || !waiting) return null;
  return (
    <div role="region" aria-label="Demo controls" className="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-xl bg-warning-bg px-4 py-3 text-small ring-1 ring-warning-ring">
      <div className="min-w-0">
        <p className="font-semibold text-text">Demo: {waitingOn.replace(/^Waiting/, "waiting")}</p>
        <p className="mt-0.5 text-text-secondary">Make them move now instead of waiting. Reset undoes it like everything else.</p>
      </div>
      <button
        type="button"
        disabled={make.isPending}
        onClick={() => make.mutate(undefined)}
        className="rounded-lg bg-surface px-3 py-1 font-semibold text-text ring-1 ring-border hover:ring-accent disabled:opacity-60"
      >
        Make them move now
      </button>
    </div>
  );
}
