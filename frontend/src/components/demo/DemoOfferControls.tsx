import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import api from "../../lib/api";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../context/ToastContext";
import { getApiError } from "../../lib/utils";

interface Controls {
  in_demo: boolean;
  house_club?: string;
  side?: "seller" | "buyer";
  house_move?: boolean;
  actions?: ("accept" | "counter" | "reject" | "withdraw" | "sell_to_rival")[];
  /** What its rules would do: "counter at £10m". */
  rules?: string | null;
  /** Other house clubs' open offers for him (selling side). */
  rivals?: { club: string; fee_amount: string }[];
  /** House clubs that could bid against you now. */
  rival_clubs?: { id: string; name: string }[];
}

const LABEL: Record<string, string> = {
  accept: "Accept", counter: "Counter", reject: "Reject", withdraw: "Walk away", sell_to_rival: "Sell to the rival",
};
const BUTTON = "rounded-lg bg-surface px-3 py-1 font-semibold text-text ring-1 ring-border hover:ring-accent disabled:opacity-60";
const INPUT = "w-20 rounded-lg bg-surface px-2 py-1 text-input lg:text-body text-text ring-1 ring-input-border";
const millions = (v: string) => (Number(v) > 0 ? Math.round(Number(v) * 1_000_000) : undefined);

/**
 * Demo mode, on an offer in your own demo (backend demo/house.py):
 * - where it's the house club's move: what its rules say, and make it
 *   accept, counter or reject now (`make`); with a rival's offer on the
 *   table, it can sell to the rival instead;
 * - for a house club's player: have another house club bid against you now
 *   (`add_rival`), at a fee you choose or its own.
 * Hidden on every other offer.
 */
export default function DemoOfferControls({ offerId }: { offerId: string }) {
  const { canDemo } = useAuth();
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [fee, setFee] = useState("");
  const [rivalClub, setRivalClub] = useState("");
  const [rivalFee, setRivalFee] = useState("");
  const { data } = useQuery<Controls>({
    queryKey: ["demo", "offer", offerId],
    queryFn: () => api.get<Controls>(`/demo/offers/${offerId}`).then((r) => r.data),
    enabled: canDemo,
    refetchInterval: 10_000,
  });
  const make = useMutation({
    mutationFn: (body: { action: string; fee_amount?: number }) => api.post(`/demo/offers/${offerId}/make`, body),
    onSuccess: () => {
      setFee("");
      queryClient.invalidateQueries();
      addToast(`${data?.house_club ?? "The house club"} has answered.`, "success");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't make that move."), "error"),
  });
  const rival = useMutation({
    mutationFn: (body: { club_id?: string; fee_amount?: number }) => api.post(`/demo/offers/${offerId}/rival`, body),
    onSuccess: () => {
      setRivalFee("");
      queryClient.invalidateQueries();
      addToast("Another club has made an offer for him.", "success");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't add a rival offer."), "error"),
  });
  if (!data?.in_demo) return null;
  const moves = data.house_move && data.actions?.length ? data.actions : [];
  const rivalClubs = data.rival_clubs ?? [];
  if (!moves.length && !rivalClubs.length) return null;
  const amount = millions(fee);
  return (
    <div role="region" aria-label="Demo controls" className="mb-4 space-y-3 rounded-xl bg-warning-bg px-4 py-3 text-small ring-1 ring-warning-ring">
      {moves.length > 0 && (
        <div>
          <p className="font-semibold text-text">Demo: make {data.house_club} answer now</p>
          <p className="mt-0.5 text-text-secondary">
            {data.rules ? `Its rules say: ${data.rules}. ` : ""}Choose its answer instead of waiting. Reset undoes it like everything else.
          </p>
          {!!data.rivals?.length && (
            <p className="mt-0.5 text-text-secondary">
              Also on the table: {data.rivals.map((r) => `${r.club} £${+(Number(r.fee_amount) / 1e6).toFixed(1)}m`).join(", ")}.
            </p>
          )}
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {moves.map((a) =>
              a === "counter" ? (
                <span key={a} className="flex items-center gap-1">
                  <input
                    type="number"
                    min="0"
                    step="0.5"
                    value={fee}
                    onChange={(e) => setFee(e.target.value)}
                    placeholder="£m"
                    aria-label="Counter fee in millions of pounds"
                    className={INPUT}
                  />
                  <button type="button" disabled={make.isPending} onClick={() => make.mutate({ action: "counter", fee_amount: amount })} className={BUTTON}>
                    Counter{amount ? "" : " (its price)"}
                  </button>
                </span>
              ) : (
                <button key={a} type="button" disabled={make.isPending} onClick={() => make.mutate({ action: a })} className={BUTTON}>
                  {LABEL[a]}
                </button>
              ),
            )}
          </div>
        </div>
      )}
      {rivalClubs.length > 0 && (
        <div className={moves.length ? "border-t border-warning-ring pt-3" : ""}>
          <p className="font-semibold text-text">Demo: another club bids for him</p>
          <p className="mt-0.5 text-text-secondary">
            A rival offer to {data.house_club}, now. On your offer, {data.house_club} only ever says it has a better one, never whose or how much.
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <select value={rivalClub} onChange={(e) => setRivalClub(e.target.value)} aria-label="Rival club" className="rounded-lg bg-surface px-2 py-1 text-input lg:text-body text-text ring-1 ring-input-border">
              <option value="">Any house club</option>
              {rivalClubs.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <input
              type="number"
              min="0"
              step="0.5"
              value={rivalFee}
              onChange={(e) => setRivalFee(e.target.value)}
              placeholder="£m"
              aria-label="Rival fee in millions of pounds"
              className={INPUT}
            />
            <button
              type="button"
              disabled={rival.isPending}
              onClick={() => rival.mutate({ club_id: rivalClub || undefined, fee_amount: millions(rivalFee) })}
              className={BUTTON}
            >
              Add a rival offer{millions(rivalFee) ? "" : " (its price)"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
